use rusqlite::{params, Connection};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::path::Path;
use url::Url;

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Profile {
    pub id: String,
    pub name: String,
    pub server_url: String,
}

pub fn normalize_site(input: &str) -> Result<Url, String> {
    let mut url =
        Url::parse(input.trim()).map_err(|_| "Enter a full HTTPS site address.".to_string())?;
    if url.scheme() != "https" || url.host_str().is_none() {
        return Err("Use an HTTPS ERPNext site with a valid TLS certificate.".into());
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err("Do not include a username or password in the site address.".into());
    }
    if !matches!(url.path().trim_end_matches('/'), "" | "/pos" | "/login") {
        return Err("Use the site root or its /pos link, without a subdirectory.".into());
    }
    url.set_path("/");
    url.set_query(None);
    url.set_fragment(None);
    Ok(url)
}

pub fn site_id(site: &Url) -> String {
    format!("{:x}", Sha256::digest(site.as_str().as_bytes()))[..24].to_string()
}

pub fn allowed_navigation(url: &Url, origin: &url::Origin, allow_blank: bool) -> bool {
    (url.scheme() == "https" && &url.origin() == origin)
        || (url.scheme() == "blob" && &url.origin() == origin)
        || (allow_blank && url.as_str() == "about:blank")
}

pub fn connect(path: &Path) -> Result<Connection, String> {
    let db = Connection::open(path).map_err(|e| e.to_string())?;
    db.busy_timeout(std::time::Duration::from_secs(5))
        .map_err(|e| e.to_string())?;
    let version: i64 = db
        .pragma_query_value(None, "user_version", |row| row.get(0))
        .map_err(|e| e.to_string())?;
    if version > 1 {
        return Err("This connection database requires a newer desktop application. Install the newer version before opening it.".into());
    }
    db.execute_batch(
        "PRAGMA journal_mode=WAL;
         CREATE TABLE IF NOT EXISTS connections (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            server_url TEXT NOT NULL UNIQUE,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
         );
         PRAGMA user_version=1;",
    )
    .map_err(|e| e.to_string())?;
    Ok(db)
}

fn profile(row: &rusqlite::Row<'_>) -> rusqlite::Result<Profile> {
    Ok(Profile {
        id: row.get(0)?,
        name: row.get(1)?,
        server_url: row.get(2)?,
    })
}

pub fn list(db: &Connection) -> Result<Vec<Profile>, String> {
    let mut stmt = db
        .prepare("SELECT id,name,server_url FROM connections ORDER BY updated_at DESC,name,id")
        .map_err(|e| e.to_string())?;
    let rows = stmt.query_map([], profile).map_err(|e| e.to_string())?;
    rows.collect::<rusqlite::Result<Vec<_>>>()
        .map_err(|e| e.to_string())
}

pub fn get(db: &Connection, id: &str) -> Result<Profile, String> {
    db.query_row(
        "SELECT id,name,server_url FROM connections WHERE id=?1",
        [id],
        profile,
    )
    .map_err(|_| "Saved connection not found. Select or save a connection first.".into())
}

pub fn save(db: &Connection, id: Option<&str>, name: &str, input: &str) -> Result<Profile, String> {
    let name = name.trim();
    if name.is_empty() || name.chars().count() > 80 || name.chars().any(char::is_control) {
        return Err("Enter a connection name between 1 and 80 characters.".into());
    }
    let site = normalize_site(input)?;
    let key = site_id(&site);
    if let Some(existing_id) = id {
        let existing = get(db, existing_id)?;
        if existing.server_url != site.as_str() {
            return Err(
                "A saved connection's site cannot change. Add a new connection for that site."
                    .into(),
            );
        }
    }
    db.execute(
        "INSERT INTO connections (id,name,server_url) VALUES (?1,?2,?3)
         ON CONFLICT(id) DO UPDATE SET name=excluded.name,updated_at=CURRENT_TIMESTAMP",
        params![key, name, site.as_str()],
    )
    .map_err(|e| e.to_string())?;
    get(db, &key)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn canonicalizes_pos_links_without_credentials() {
        let url = normalize_site(" https://SHOP.example/pos?v=1#/history ").unwrap();
        assert_eq!(url.as_str(), "https://shop.example/");
        assert_eq!(
            site_id(&url),
            site_id(&normalize_site("https://shop.example/login").unwrap())
        );
        for bad in [
            "http://shop.example",
            "https://user:secret@shop.example",
            "file:///pos",
            "https://shop.example/subdir",
            "not a site",
        ] {
            assert!(normalize_site(bad).is_err(), "accepted {bad}");
        }
    }

    #[test]
    fn separates_sites_and_ports_and_restricts_navigation() {
        let site = normalize_site("https://shop.example").unwrap();
        let origin = site.origin();
        assert!(allowed_navigation(
            &site.join("login?redirect-to=/pos").unwrap(),
            &origin,
            false
        ));
        assert!(allowed_navigation(
            &Url::parse("blob:https://shop.example/receipt").unwrap(),
            &origin,
            true
        ));
        assert!(allowed_navigation(
            &Url::parse("about:blank").unwrap(),
            &origin,
            true
        ));
        for bad in [
            "https://shop.example.evil.test/",
            "https://shop.example:8443/",
            "http://shop.example/",
            "tauri://localhost/",
            "javascript:alert(1)",
        ] {
            assert!(!allowed_navigation(
                &Url::parse(bad).unwrap(),
                &origin,
                true
            ));
        }
        assert_ne!(
            site_id(&site),
            site_id(&normalize_site("https://shop.example:8443").unwrap())
        );
    }

    #[test]
    fn persists_connections_without_retargeting_offline_data() {
        let db = connect(Path::new(":memory:")).unwrap();
        let a = save(&db, None, " Shop ", "https://shop.example/pos").unwrap();
        assert_eq!(a.name, "Shop");
        save(&db, Some(&a.id), "Renamed", &a.server_url).unwrap();
        assert!(save(&db, Some(&a.id), "Different", "https://other.example").is_err());
        save(&db, None, "Other", "https://other.example").unwrap();
        assert_eq!(list(&db).unwrap().len(), 2);
        assert_eq!(get(&db, &a.id).unwrap().name, "Renamed");
        assert!(save(&db, None, "", "https://shop.example").is_err());
        assert!(get(&db, "missing").is_err());
    }

    #[test]
    fn reopens_saved_connections_and_refuses_a_newer_database() {
        let folder = std::env::temp_dir().join(format!(
            "esafepos-desktop-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&folder).unwrap();
        let path = folder.join("connections.sqlite3");
        let saved = {
            let db = connect(&path).unwrap();
            save(&db, None, "Till", "https://shop.example").unwrap()
        };
        {
            let db = connect(&path).unwrap();
            assert_eq!(get(&db, &saved.id).unwrap().server_url, saved.server_url);
            db.pragma_update(None, "user_version", 2).unwrap();
        }
        assert!(connect(&path).is_err());
        std::fs::remove_file(&path).unwrap();
        // Closing the final WAL connection checkpoints and removes its journals.
        std::fs::remove_dir(&folder).unwrap();
    }
}
