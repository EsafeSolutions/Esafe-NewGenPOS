#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod connections;

use connections::{allowed_navigation, normalize_site, Profile};
use serde::Serialize;
use std::{
    path::PathBuf,
    sync::atomic::{AtomicBool, AtomicU64, Ordering},
    time::{Duration, Instant},
};
use tauri::webview::{NewWindowFeatures, NewWindowResponse};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_updater::UpdaterExt;
use url::Url;

struct DesktopState {
    data_dir: PathBuf,
    updating: AtomicBool,
}

fn launcher_url(url: &Url) -> bool {
    (url.scheme() == "tauri" && url.host_str() == Some("localhost"))
        || (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"))
        || (cfg!(debug_assertions)
            && url.origin() == Url::parse("http://127.0.0.1:1420").unwrap().origin())
}

// Explicit caller checks also cover application commands, which are not
// automatically restricted by plugin capability permissions in Tauri.
fn require_launcher(window: &tauri::WebviewWindow) -> Result<(), String> {
    if window.label() != "main" || !launcher_url(&window.url().map_err(|e| e.to_string())?) {
        return Err("This operation is available only in the desktop connection screen.".into());
    }
    Ok(())
}

fn database(state: &DesktopState) -> Result<rusqlite::Connection, String> {
    connections::connect(&state.data_dir.join("desktop.sqlite3"))
}

#[tauri::command]
fn list_connections(
    window: tauri::WebviewWindow,
    state: tauri::State<DesktopState>,
) -> Result<Vec<Profile>, String> {
    require_launcher(&window)?;
    connections::list(&database(&state)?)
}

#[tauri::command]
fn save_connection(
    window: tauri::WebviewWindow,
    state: tauri::State<DesktopState>,
    id: Option<String>,
    name: String,
    server_url: String,
) -> Result<Profile, String> {
    require_launcher(&window)?;
    connections::save(&database(&state)?, id.as_deref(), &name, &server_url)
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct ConnectionCheck {
    latency_ms: u128,
}

#[tauri::command]
async fn test_connection(
    window: tauri::WebviewWindow,
    server_url: String,
) -> Result<ConnectionCheck, String> {
    require_launcher(&window)?;
    let site = normalize_site(&server_url)?;
    let origin = site.origin();
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(12))
        .redirect(reqwest::redirect::Policy::custom(move |attempt| {
            if attempt.url().origin() == origin && attempt.previous().len() < 3 {
                attempt.follow()
            } else {
                attempt.stop()
            }
        }))
        .build()
        .map_err(|e| e.to_string())?;
    let started = Instant::now();
    let mut response = client.get(site.join("assets/esafepos/pos/offline-assets.json").map_err(|e| e.to_string())?)
        .send().await.map_err(|_| "Could not reach the site. Check the address, internet connection and TLS certificate. You can still open a saved POS cache during an outage.".to_string())?;
    if !response.status().is_success() {
        return Err(format!("EsafePOS assets were not available (HTTP {}). Check that EsafePOS is installed and built on this site.", response.status().as_u16()));
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|e| e.to_string())? {
        if bytes.len() + chunk.len() > 262_144 {
            return Err("The site returned an invalid POS asset manifest.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    let assets: Vec<String> = serde_json::from_slice(&bytes).map_err(|_| "The site did not return EsafePOS assets. Check that the address points to your EsafePOS site, not a login proxy.".to_string())?;
    if !assets.iter().any(|v| v == "pos.js") || !assets.iter().any(|v| v == "pos.css") {
        return Err("The site does not have a complete EsafePOS build.".into());
    }
    Ok(ConnectionCheck {
        latency_ms: started.elapsed().as_millis(),
    })
}

static POPUP_ID: AtomicU64 = AtomicU64::new(1);

fn popup(
    app: &tauri::AppHandle,
    url: Url,
    features: NewWindowFeatures,
    origin: url::Origin,
    data: PathBuf,
) -> NewWindowResponse<tauri::Wry> {
    if !allowed_navigation(&url, &origin, true) {
        return NewWindowResponse::Deny;
    }
    let label = format!("pos-popup-{}", POPUP_ID.fetch_add(1, Ordering::Relaxed));
    let child_app = app.clone();
    let child_origin = origin.clone();
    let child_data = data.clone();
    let result = WebviewWindowBuilder::new(
        app,
        label,
        WebviewUrl::External(Url::parse("about:blank").unwrap()),
    )
    .window_features(features)
    .data_directory(data)
    .title("EsafePOS — Document or customer display")
    .on_navigation(move |next| allowed_navigation(next, &origin, true))
    .on_new_window(move |next, features| {
        popup(
            &child_app,
            next,
            features,
            child_origin.clone(),
            child_data.clone(),
        )
    })
    .build();
    match result {
        Ok(window) => NewWindowResponse::Create { window },
        Err(_) => NewWindowResponse::Deny,
    }
}

#[tauri::command]
async fn open_pos(
    app: tauri::AppHandle,
    window: tauri::WebviewWindow,
    state: tauri::State<'_, DesktopState>,
    id: String,
) -> Result<(), String> {
    require_launcher(&window)?;
    if state.updating.load(Ordering::SeqCst) {
        return Err("A desktop update is being installed. Wait for it to finish.".into());
    }
    let profile = connections::get(&database(&state)?, &id)?;
    let site = normalize_site(&profile.server_url)?;
    // IDs used for labels and paths always come from the normalized site,
    // never from a caller-provided filesystem component.
    let key = connections::site_id(&site);
    let label = format!("pos-{key}");
    if let Some(existing) = app.get_webview_window(&label) {
        existing.show().map_err(|e| e.to_string())?;
        existing.unminimize().map_err(|e| e.to_string())?;
        return existing.set_focus().map_err(|e| e.to_string());
    }
    let origin = site.origin();
    let data = state.data_dir.join("sites").join(&key);
    std::fs::create_dir_all(&data).map_err(|e| e.to_string())?;
    let child_data = data.clone();
    let child_origin = origin.clone();
    let child_app = app.clone();
    WebviewWindowBuilder::new(
        &app,
        label,
        WebviewUrl::External(site.join("pos").map_err(|e| e.to_string())?),
    )
    .title(format!("EsafePOS — {}", profile.name))
    .inner_size(1440.0, 960.0)
    .min_inner_size(800.0, 600.0)
    .data_directory(data)
    .on_navigation(move |next| allowed_navigation(next, &origin, false))
    .on_new_window(move |next, features| {
        popup(
            &child_app,
            next,
            features,
            child_origin.clone(),
            child_data.clone(),
        )
    })
    .build()
    .map_err(|e| format!("Could not open the POS window: {e}"))?;
    Ok(())
}

fn updater_settings() -> Option<(&'static str, &'static str)> {
    let endpoint = option_env!("ESAFEPOS_UPDATER_URL")?;
    let key = option_env!("ESAFEPOS_UPDATER_PUBLIC_KEY")?;
    if key.trim().is_empty()
        || !Url::parse(endpoint).is_ok_and(|u| {
            u.scheme() == "https"
                && u.host_str().is_some()
                && u.username().is_empty()
                && u.password().is_none()
        })
    {
        return None;
    }
    Some((endpoint, key))
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct DesktopInfo {
    version: String,
    updater_configured: bool,
}

#[tauri::command]
fn desktop_info(
    app: tauri::AppHandle,
    window: tauri::WebviewWindow,
) -> Result<DesktopInfo, String> {
    require_launcher(&window)?;
    Ok(DesktopInfo {
        version: app.package_info().version.to_string(),
        updater_configured: updater_settings().is_some(),
    })
}

#[derive(Serialize)]
struct UpdateInfo {
    version: String,
    notes: String,
}

async fn available_update(
    app: &tauri::AppHandle,
) -> Result<Option<tauri_plugin_updater::Update>, String> {
    let (endpoint, key) = updater_settings()
        .ok_or("No signed desktop update service is configured for this build.")?;
    app.updater_builder()
        .pubkey(key)
        .endpoints(vec![Url::parse(endpoint).map_err(|e| e.to_string())?])
        .map_err(|e| e.to_string())?
        .timeout(Duration::from_secs(30))
        .build()
        .map_err(|e| e.to_string())?
        .check()
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn check_desktop_update(
    app: tauri::AppHandle,
    window: tauri::WebviewWindow,
) -> Result<Option<UpdateInfo>, String> {
    require_launcher(&window)?;
    Ok(available_update(&app).await?.map(|update| UpdateInfo {
        version: update.version,
        notes: update.body.unwrap_or_default(),
    }))
}

#[tauri::command]
async fn install_desktop_update(
    app: tauri::AppHandle,
    window: tauri::WebviewWindow,
    state: tauri::State<'_, DesktopState>,
    expected_version: String,
) -> Result<(), String> {
    require_launcher(&window)?;
    if app.webview_windows().keys().any(|label| label != "main") {
        return Err("Close every POS, document and customer display window before updating. Finish active work first.".into());
    }
    if state.updating.swap(true, Ordering::SeqCst) {
        return Err("An update is already in progress.".into());
    }
    let result = async {
        let update = available_update(&app)
            .await?
            .ok_or("The desktop update is no longer available.")?;
        if update.version != expected_version {
            return Err("The available version changed. Check for updates again.".into());
        }
        update
            .download_and_install(|_, _| {}, || {})
            .await
            .map_err(|e| e.to_string())?;
        app.restart();
        #[allow(unreachable_code)]
        Ok(())
    }
    .await;
    state.updating.store(false, Ordering::SeqCst);
    result
}

fn main() {
    let mut builder = tauri::Builder::default();
    if let Some((_, key)) = updater_settings() {
        builder = builder.plugin(tauri_plugin_updater::Builder::new().pubkey(key).build());
    }
    builder
        .setup(|app| {
            let data_dir = if cfg!(debug_assertions) {
                std::env::var_os("ESAFEPOS_DESKTOP_TEST_DATA_DIR")
                    .map(PathBuf::from)
                    .unwrap_or(app.path().app_local_data_dir()?)
            } else {
                app.path().app_local_data_dir()?
            };
            std::fs::create_dir_all(&data_dir)?;
            connections::connect(&data_dir.join("desktop.sqlite3"))
                .map_err(std::io::Error::other)?;
            let launcher_data = data_dir.join("launcher");
            std::fs::create_dir_all(&launcher_data)?;
            app.manage(DesktopState {
                data_dir,
                updating: AtomicBool::new(false),
            });
            WebviewWindowBuilder::from_config(app.handle(), &app.config().app.windows[0])?
                .data_directory(launcher_data)
                .on_navigation(launcher_url)
                .build()?;
            Ok(())
        })
        .on_window_event(|window, event| {
            // Keep the connection screen available while trading. Closing the
            // last POS window returns to it instead of losing the workspace.
            let app = window.app_handle();
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if window.label() == "main"
                    && app.webview_windows().keys().any(|label| label != "main")
                {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
            if matches!(event, tauri::WindowEvent::Destroyed) && window.label() != "main" {
                if let Some(main) = app.get_webview_window("main") {
                    let _ = main.show();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            list_connections,
            save_connection,
            test_connection,
            open_pos,
            desktop_info,
            check_desktop_update,
            install_desktop_update
        ])
        .run(tauri::generate_context!())
        .expect("EsafePOS could not start");
}
