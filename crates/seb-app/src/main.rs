mod applications;
mod assets;
mod browser_pane;
mod clipboard;
mod dialogs;
mod i18n;
mod overlays;
mod shell;
mod style;
mod taskbar;

use seb_config::loader::{
    format_config_summary, load_from_resource, write_seb_config_file, LoadStatus,
};
use seb_config::settings::{
    AppConfig, LogLevel, SEB_APPLICATION_VERSION, SEB_COMPATIBILITY_VERSION,
};
use seb_config::compute_browser_exam_key;
use shell::{LaunchOptions, SebAppShell};
use std::io::{self, Write as _};
use std::path::PathBuf;
use std::process::ExitCode;

fn print_help() {
    println!(
        "Safe Exam Browser for Linux {SEB_APPLICATION_VERSION} (SEB/{SEB_COMPATIBILITY_VERSION}) — Rust"
    );
    println!();
    println!("Usage: safe-exam-browser [OPTIONS] [resource]");
    println!();
    println!("Options:");
    println!("  -h, --help                   Displays help on commandline options.");
    println!("  -v, --version                Displays version information.");
    println!("  -c, --config <file>          Load settings from a JSON file or .seb configuration.");
    println!("  --privacy-first              Mask OS/UA/JS platform as official Windows SEB (Windows 10,");
    println!("                               DESKTOP-XXXXXXX, SEB/3.10.2), suppress battery/WLAN server");
    println!("                               telemetry, disable disk logs, use clean temp profile, hide paths.");
    println!("  --hostname <name>            Override reported machine hostname (e.g. DESKTOP-EXAM01).");
    println!("  --lang <en|id>               Override UI language (default: auto-detect system locale).");
    println!("  --log-level <level>          Override log verbosity (debug, info, warn, error).");
    println!("  --log-file <path>            Write redacted session logs to a local file (ignored under --privacy-first).");
    println!();
    println!("CLI Configuration Utilities (non-UI; exit after completion):");
    println!("  --check-config <file|url>    Validate a .seb/JSON configuration and print CK, BEK, and flags.");
    println!("  --generate-config <out.seb>  Create or update a .seb file from --set key=value pairs.");
    println!("  --set <key=value>            Set a plist key for --generate-config (repeatable).");
    println!("  --password <pw>              Optional password for --check-config / --generate-config / --reset-client-config.");
    println!("  --reset-client-config        Remove saved user client.seb configuration (verifies admin password if set).");
    #[cfg(feature = "dev")]
    {
        println!();
        println!("Dev Build Options:");
        println!("  --dev-bypass                 Skip strict lockdowns and environment checks (Dev Build only).");
        println!("  --anti-cheat                 Enable strict superuser anti-cheat lockdown (always enforced in User Build).");
    }
    println!();
    println!("Arguments:");
    println!("  resource                     Open a local .seb file, remote .seb URL, or seb:// / sebs:// resource.");
}

fn validate_environment() -> bool {
    if unsafe { libc::geteuid() } == 0 {
        eprintln!("Safe Exam Browser must run as an unprivileged user.");
        return false;
    }
    true
}

fn parse_log_level(raw: &str) -> Result<LogLevel, String> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "debug" => Ok(LogLevel::Debug),
        "info" => Ok(LogLevel::Info),
        "warn" | "warning" => Ok(LogLevel::Warning),
        "error" => Ok(LogLevel::Error),
        other => Err(format!(
            "Invalid --log-level '{other}' (expected: debug, info, warn, error)."
        )),
    }
}

fn prompt_terminal_password(prompt: &str) -> Option<String> {
    print!("{prompt}");
    let _ = io::stdout().flush();
    let mut buf = String::new();
    io::stdin().read_line(&mut buf).ok()?;
    let trimmed = buf.trim_end_matches(&['\r', '\n'][..]).to_string();
    if trimmed.is_empty() {
        None
    } else {
        Some(trimmed)
    }
}

fn run_check_config(resource: &str, password: Option<&str>) -> ExitCode {
    let mut loaded = load_from_resource(resource, password, false);
    if loaded.status == LoadStatus::PasswordNeeded && password.is_none() {
        if let Some(pw) = prompt_terminal_password("Configuration password: ") {
            loaded = load_from_resource(resource, Some(&pw), false);
        }
    }
    if loaded.status != LoadStatus::Success {
        eprintln!("Configuration check failed ({:?}): {}", loaded.status, loaded.message);
        return ExitCode::FAILURE;
    }
    let app_cfg = AppConfig::initialize();
    let bek = if !loaded.settings.browser.custom_browser_exam_key.trim().is_empty() {
        loaded.settings.browser.custom_browser_exam_key.trim().to_string()
    } else if !loaded.settings.browser.configuration_key.is_empty() {
        compute_browser_exam_key(
            &app_cfg.code_signature_hash,
            &app_cfg.program_build_version,
            &loaded.settings.browser.configuration_key,
            &loaded.settings.browser.exam_key_salt,
        )
    } else {
        String::new()
    };
    println!("SEB Configuration OK: {resource}");
    println!("{}", format_config_summary(&loaded.settings, &bek));
    ExitCode::SUCCESS
}

fn run_generate_config(
    out_path: &PathBuf,
    pairs: &[(String, String)],
    password: Option<&str>,
) -> ExitCode {
    if pairs.is_empty() {
        eprintln!("error: --generate-config requires at least one --set key=value pair.");
        return ExitCode::FAILURE;
    }
    match write_seb_config_file(out_path, pairs, password) {
        Ok(settings) => {
            println!("Generated SEB configuration: {}", out_path.display());
            println!("Config Key (CK): {}", settings.browser.configuration_key);
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("error: {e}");
            ExitCode::FAILURE
        }
    }
}

fn run_reset_client_config(password: Option<&str>) -> ExitCode {
    let app_cfg = AppConfig::initialize();
    let path = &app_cfg.app_data_file_path;
    if !path.is_file() {
        println!("No user client configuration found at {}.", path.display());
        return ExitCode::SUCCESS;
    }
    let path_str = path.to_string_lossy().to_string();
    let loaded = load_from_resource(&path_str, Some(""), true);
    if loaded.status == LoadStatus::Success && !loaded.settings.security.admin_password_hash.is_empty() {
        let supplied = password
            .map(|s| s.to_string())
            .or_else(|| prompt_terminal_password("Administrator password required to reset client.seb: "));
        let Some(pw) = supplied else {
            eprintln!("Aborted: administrator password required.");
            return ExitCode::FAILURE;
        };
        if !browser_pane::verify_password_or_hash(&pw, &loaded.settings.security.admin_password_hash) {
            eprintln!("error: incorrect administrator password.");
            return ExitCode::FAILURE;
        }
    }
    match std::fs::remove_file(path) {
        Ok(()) => {
            println!("Removed user client configuration: {}", path.display());
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("error: failed to remove {}: {e}", path.display());
            ExitCode::FAILURE
        }
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();

    let mut resource: Option<String> = None;
    let mut privacy_first = false;
    let mut custom_hostname: Option<String> = None;
    let mut lang_override: Option<String> = None;
    let mut log_level_override: Option<LogLevel> = None;
    let mut log_file_path: Option<PathBuf> = None;
    let mut check_config_target: Option<String> = None;
    let mut generate_config_path: Option<PathBuf> = None;
    let mut generate_pairs: Vec<(String, String)> = Vec::new();
    let mut cli_password: Option<String> = None;
    let mut reset_client_config = false;
    #[allow(unused_mut)]
    let mut dev_bypass = false;
    #[cfg(feature = "dev")]
    let mut anti_cheat_flag = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => {
                print_help();
                return ExitCode::SUCCESS;
            }
            "-v" | "--version" => {
                println!("safe-exam-browser {SEB_APPLICATION_VERSION} (SEB/{SEB_COMPATIBILITY_VERSION})");
                return ExitCode::SUCCESS;
            }
            "-c" | "--config" => {
                if i + 1 < args.len() {
                    resource = Some(args[i + 1].clone());
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --config requires a file or URL argument.");
                    return ExitCode::FAILURE;
                }
            }
            "--privacy-first" => {
                privacy_first = true;
            }
            "--hostname" => {
                if i + 1 < args.len() {
                    let h = args[i + 1].trim().to_string();
                    if h.is_empty() {
                        eprintln!("error: --hostname requires a non-empty machine name (e.g. DESKTOP-EXAM01).");
                        return ExitCode::FAILURE;
                    }
                    custom_hostname = Some(h);
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --hostname requires a machine name (e.g. DESKTOP-EXAM01).");
                    return ExitCode::FAILURE;
                }
            }
            "--lang" => {
                if i + 1 < args.len() {
                    lang_override = Some(args[i + 1].clone());
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --lang requires a language code (e.g. en, id).");
                    return ExitCode::FAILURE;
                }
            }
            "--log-level" => {
                if i + 1 < args.len() {
                    match parse_log_level(&args[i + 1]) {
                        Ok(lvl) => log_level_override = Some(lvl),
                        Err(e) => {
                            eprintln!("error: {e}");
                            return ExitCode::FAILURE;
                        }
                    }
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --log-level requires an argument (debug|info|warn|error).");
                    return ExitCode::FAILURE;
                }
            }
            "--log-file" => {
                if i + 1 < args.len() {
                    log_file_path = Some(PathBuf::from(&args[i + 1]));
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --log-file requires a file path.");
                    return ExitCode::FAILURE;
                }
            }
            "--check-config" => {
                if i + 1 < args.len() {
                    check_config_target = Some(args[i + 1].clone());
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --check-config requires a file or URL argument.");
                    return ExitCode::FAILURE;
                }
            }
            "--generate-config" => {
                if i + 1 < args.len() {
                    generate_config_path = Some(PathBuf::from(&args[i + 1]));
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --generate-config requires an output .seb file path.");
                    return ExitCode::FAILURE;
                }
            }
            "--set" => {
                if i + 1 < args.len() {
                    let raw = &args[i + 1];
                    if let Some((k, v)) = raw.split_once('=') {
                        generate_pairs.push((k.to_string(), v.to_string()));
                    } else {
                        eprintln!("error: --set expects key=value, got '{raw}'.");
                        return ExitCode::FAILURE;
                    }
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --set requires a key=value argument.");
                    return ExitCode::FAILURE;
                }
            }
            "--password" => {
                if i + 1 < args.len() {
                    cli_password = Some(args[i + 1].clone());
                    i += 2;
                    continue;
                } else {
                    eprintln!("error: --password requires a value.");
                    return ExitCode::FAILURE;
                }
            }
            "--reset-client-config" => {
                reset_client_config = true;
            }
            #[cfg(feature = "dev")]
            "--dev-bypass" => {
                dev_bypass = true;
            }
            #[cfg(feature = "dev")]
            "--anti-cheat" => {
                anti_cheat_flag = true;
            }
            other if other.starts_with('-') => {
                eprintln!("Unknown option: {other}");
                return ExitCode::FAILURE;
            }
            pos => {
                if resource.is_none() {
                    resource = Some(pos.to_string());
                }
            }
        }
        i += 1;
    }

    // Initialize I18n before running any CLI or GUI flow
    i18n::init_language(lang_override.as_deref());

    // Handle non-UI CLI configuration utilities immediately without starting GTK
    if let Some(ref target) = check_config_target {
        return run_check_config(target, cli_password.as_deref());
    }
    if let Some(ref out_path) = generate_config_path {
        return run_generate_config(out_path, &generate_pairs, cli_password.as_deref());
    }
    if reset_client_config {
        return run_reset_client_config(cli_password.as_deref());
    }

    if !dev_bypass && !validate_environment() {
        return ExitCode::FAILURE;
    }

    #[cfg(not(feature = "dev"))]
    {
        // Prevent non-root debuggers/tracers from attaching via ptrace in User Build (AGENTS.md).
        unsafe {
            libc::prctl(libc::PR_SET_DUMPABLE, 0, 0, 0, 0);
        }
    }

    // Prevent libsoup-3.0 inside WebKitNetworkProcess from attempting Kerberos/SPNEGO Negotiate
    // auth on SSO endpoints (e.g. Microsoft Entra) and emitting gssapi-WARNING without tickets.
    if std::env::var_os("SOUP_GSSAPI_BLOCKLISTED_URIS").is_none() {
        std::env::set_var("SOUP_GSSAPI_BLOCKLISTED_URIS", "https://,http://");
    }
    // Avoid WebKitGTK 2.54+ DMA-BUF renderer stalls/freezes on Wayland/hybrid GPUs
    if std::env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none() {
        std::env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }
    // Avoid GStreamer 1.28 + PipeWire DMA-BUF / GL sink camera flicker & black-frame-on-restart in WebKitGTK 2.54+
    if std::env::var_os("WEBKIT_GST_DMABUF_SINK_DISABLED").is_none() {
        std::env::set_var("WEBKIT_GST_DMABUF_SINK_DISABLED", "1");
    }
    if std::env::var_os("WEBKIT_GST_DISABLE_GL_SINK").is_none() {
        std::env::set_var("WEBKIT_GST_DISABLE_GL_SINK", "1");
    }
    // Prevent WebKitGTK from suspending camera/proctoring <video> elements toggled from display:none
    if std::env::var_os("WEBKIT_GST_ALLOW_PLAYBACK_OF_INVISIBLE_VIDEOS").is_none() {
        std::env::set_var("WEBKIT_GST_ALLOW_PLAYBACK_OF_INVISIBLE_VIDEOS", "1");
    }

    if gtk::init().is_err() {
        eprintln!("Failed to initialize GTK3 display.");
        return ExitCode::FAILURE;
    }

    style::install_light_theme();

    #[cfg(feature = "dev")]
    let strict_lockdown = anti_cheat_flag && !dev_bypass;
    #[cfg(not(feature = "dev"))]
    let strict_lockdown = true;

    let opts = LaunchOptions {
        resource,
        dev_bypass,
        strict_lockdown,
        privacy_first,
        custom_hostname,
        log_level_override,
        log_file_path,
    };

    match SebAppShell::launch(opts) {
        Ok(_shell) => {
            gtk::main();
            ExitCode::SUCCESS
        }
        Err(msg) => {
            if msg == "Client configuration saved successfully." {
                ExitCode::SUCCESS
            } else {
                eprintln!("{msg}");
                ExitCode::FAILURE
            }
        }
    }
}
