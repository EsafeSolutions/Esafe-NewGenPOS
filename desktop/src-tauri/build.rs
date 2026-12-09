fn main() {
    println!("cargo:rerun-if-env-changed=ESAFEPOS_UPDATER_URL");
    println!("cargo:rerun-if-env-changed=ESAFEPOS_UPDATER_PUBLIC_KEY");
    tauri_build::build()
}
