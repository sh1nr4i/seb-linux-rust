use std::sync::atomic::{AtomicU8, Ordering};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum Language {
    En = 0,
    Id = 1,
}

static CURRENT_LANG: AtomicU8 = AtomicU8::new(Language::En as u8);

/// Detects language from an optional explicit `--lang <code>` argument or POSIX locale env vars.
pub fn detect_language(override_code: Option<&str>) -> Language {
    if let Some(code) = override_code {
        return parse_language_code(code);
    }
    for var in ["LC_ALL", "LC_MESSAGES", "LANG"] {
        if let Ok(val) = std::env::var(var) {
            let trimmed = val.trim();
            if !trimmed.is_empty() && !trimmed.eq_ignore_ascii_case("C") && !trimmed.eq_ignore_ascii_case("POSIX") {
                return parse_language_code(trimmed);
            }
        }
    }
    Language::En
}

pub fn parse_language_code(code: &str) -> Language {
    let lower = code.trim().to_ascii_lowercase();
    if lower == "id" || lower.starts_with("id_") || lower.starts_with("id-") || lower == "in" || lower.starts_with("in_") {
        Language::Id
    } else {
        Language::En
    }
}

pub fn init_language(override_code: Option<&str>) -> Language {
    let lang = detect_language(override_code);
    CURRENT_LANG.store(lang as u8, Ordering::Relaxed);
    lang
}

#[allow(dead_code)]
pub fn set_language(lang: Language) {
    CURRENT_LANG.store(lang as u8, Ordering::Relaxed);
}

pub fn current_language() -> Language {
    match CURRENT_LANG.load(Ordering::Relaxed) {
        1 => Language::Id,
        _ => Language::En,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[allow(dead_code)]
pub enum TextKey {
    AppTitle,
    BackTooltip,
    ForwardTooltip,
    ReloadTooltip,
    HomeTooltip,
    AddressPlaceholder,
    DownloadsTooltip,
    DownloadsEmpty,
    DownloadStatusCompleted,
    DownloadStatusCancelled,
    DownloadStatusFailed,
    DownloadOpenButton,
    DownloadCancelTooltip,
    DownloadsNotAllowedTitle,
    DownloadsNotAllowedMessage,
    MenuTooltip,
    MenuPageZoom,
    MenuTextZoom,
    MenuResetZoomTooltip,
    MenuFindInPage,
    MenuDeveloperConsole,
    FindPlaceholder,
    FindPrevTooltip,
    FindNextTooltip,
    FindCaseTooltip,
    MinimizeTooltip,
    MaximizeTooltip,
    RestoreTooltip,
    CloseWindowTooltip,
    MainWindowCannotCloseTooltip,
    ReloadConfirmTitle,
    ReloadConfirmMessage,
    HomeConfirmTitle,
    HomeConfirmDefaultMessage,
    QuitConfirmTitle,
    QuitConfirmMessage,
    QuitPasswordTitle,
    QuitPasswordMessage,
    LoadErrorTitle,
    LoadErrorHeading,
    LoadErrorBackButton,
    VerificatorTitle,
    VerificatorHeader,
    VerificatorConfigKey,
    VerificatorBek,
    ProctoringDisclaimerTitle,
    ProctoringDisclaimerHeading,
    ProctoringDisclaimerBody,
    ProctoringDisclaimerAccept,
    ProctoringDisclaimerCancel,
    ActionCenterWindowsHeader,
    ActionCenterAppsHeader,
    ActionCenterAbout,
    ActionCenterLog,
    ActionCenterKeyboard,
    ActionCenterNetwork,
    ActionCenterAudio,
    ActionCenterBattery,
    ActionCenterClock,
    ActionCenterRaiseHand,
    ActionCenterProctoring,
    ActionCenterOsk,
    ActionCenterQuit,
    FileDialogUploadSingle,
    FileDialogUploadMultiple,
    FileDialogSaveDownload,
    FileDialogSelectButton,
    FileDialogSaveButton,
    FileDialogCancelButton,
    CloseButton,
    OkButton,
    CancelButton,
    YesButton,
    NoButton,
}

pub fn tr(key: TextKey) -> &'static str {
    tr_lang(current_language(), key)
}

pub fn tr_lang(lang: Language, key: TextKey) -> &'static str {
    match (lang, key) {
        // Common
        (_, TextKey::AppTitle) => "Safe Exam Browser",
        (Language::En, TextKey::CloseButton) => "Close",
        (Language::Id, TextKey::CloseButton) => "Tutup",
        (Language::En, TextKey::OkButton) => "OK",
        (Language::Id, TextKey::OkButton) => "OK",
        (Language::En, TextKey::CancelButton) => "Cancel",
        (Language::Id, TextKey::CancelButton) => "Batal",
        (Language::En, TextKey::YesButton) => "Yes",
        (Language::Id, TextKey::YesButton) => "Ya",
        (Language::En, TextKey::NoButton) => "No",
        (Language::Id, TextKey::NoButton) => "Tidak",

        // Browser chrome & toolbar
        (Language::En, TextKey::BackTooltip) => "Back (Alt+Left)",
        (Language::Id, TextKey::BackTooltip) => "Kembali (Alt+Left)",
        (Language::En, TextKey::ForwardTooltip) => "Forward (Alt+Right)",
        (Language::Id, TextKey::ForwardTooltip) => "Maju (Alt+Right)",
        (Language::En, TextKey::ReloadTooltip) => "Reload (F5)",
        (Language::Id, TextKey::ReloadTooltip) => "Muat Ulang (F5)",
        (Language::En, TextKey::HomeTooltip) => "Home / Restart Exam (Alt+Home)",
        (Language::Id, TextKey::HomeTooltip) => "Beranda / Mulai Ulang Ujian (Alt+Home)",
        (Language::En, TextKey::AddressPlaceholder) => "Enter URL...",
        (Language::Id, TextKey::AddressPlaceholder) => "Masukkan URL...",
        (Language::En, TextKey::DownloadsTooltip) => "Downloads",
        (Language::Id, TextKey::DownloadsTooltip) => "Unduhan",
        (Language::En, TextKey::DownloadsEmpty) => "No downloads yet.",
        (Language::Id, TextKey::DownloadsEmpty) => "Belum ada unduhan.",
        (Language::En, TextKey::DownloadStatusCompleted) => "Completed",
        (Language::Id, TextKey::DownloadStatusCompleted) => "Selesai",
        (Language::En, TextKey::DownloadStatusCancelled) => "Cancelled",
        (Language::Id, TextKey::DownloadStatusCancelled) => "Dibatalkan",
        (Language::En, TextKey::DownloadStatusFailed) => "Failed",
        (Language::Id, TextKey::DownloadStatusFailed) => "Gagal",
        (Language::En, TextKey::DownloadOpenButton) => "Open",
        (Language::Id, TextKey::DownloadOpenButton) => "Buka",
        (Language::En, TextKey::DownloadCancelTooltip) => "Cancel download",
        (Language::Id, TextKey::DownloadCancelTooltip) => "Batalkan unduhan",
        (Language::En, TextKey::DownloadsNotAllowedTitle) => "Download Not Allowed",
        (Language::Id, TextKey::DownloadsNotAllowedTitle) => "Unduhan Tidak Diizinkan",
        (Language::En, TextKey::DownloadsNotAllowedMessage) => {
            "Downloading files is not allowed in the current Safe Exam Browser configuration."
        }
        (Language::Id, TextKey::DownloadsNotAllowedMessage) => {
            "Mengunduh file tidak diizinkan pada konfigurasi Safe Exam Browser saat ini."
        }
        (Language::En, TextKey::MenuTooltip) => "Browser Menu",
        (Language::Id, TextKey::MenuTooltip) => "Menu Browser",
        (Language::En, TextKey::MenuPageZoom) => "Page Zoom",
        (Language::Id, TextKey::MenuPageZoom) => "Zoom Halaman",
        (Language::En, TextKey::MenuTextZoom) => "Text Zoom",
        (Language::Id, TextKey::MenuTextZoom) => "Zoom Teks",
        (Language::En, TextKey::MenuResetZoomTooltip) => "Reset Zoom (100%)",
        (Language::Id, TextKey::MenuResetZoomTooltip) => "Reset Zoom (100%)",
        (Language::En, TextKey::MenuFindInPage) => "Find in Page",
        (Language::Id, TextKey::MenuFindInPage) => "Cari di Halaman",
        (Language::En, TextKey::MenuDeveloperConsole) => "Developer Console",
        (Language::Id, TextKey::MenuDeveloperConsole) => "Konsol Pengembang",
        (Language::En, TextKey::FindPlaceholder) => "Find",
        (Language::Id, TextKey::FindPlaceholder) => "Cari",
        (Language::En, TextKey::FindPrevTooltip) => "Previous match",
        (Language::Id, TextKey::FindPrevTooltip) => "Hasil sebelumnya",
        (Language::En, TextKey::FindNextTooltip) => "Next match",
        (Language::Id, TextKey::FindNextTooltip) => "Hasil berikutnya",
        (Language::En, TextKey::FindCaseTooltip) => "Match case (Case Sensitive)",
        (Language::Id, TextKey::FindCaseTooltip) => "Cocokkan huruf besar/kecil",
        (Language::En, TextKey::MinimizeTooltip) => "Minimize",
        (Language::Id, TextKey::MinimizeTooltip) => "Perkecil",
        (Language::En, TextKey::MaximizeTooltip) => "Maximize",
        (Language::Id, TextKey::MaximizeTooltip) => "Perbesar",
        (Language::En, TextKey::RestoreTooltip) => "Restore",
        (Language::Id, TextKey::RestoreTooltip) => "Pulihkan",
        (Language::En, TextKey::CloseWindowTooltip) => "Close Window",
        (Language::Id, TextKey::CloseWindowTooltip) => "Tutup Jendela",
        (Language::En, TextKey::MainWindowCannotCloseTooltip) => "Main window cannot be closed",
        (Language::Id, TextKey::MainWindowCannotCloseTooltip) => "Jendela utama tidak dapat ditutup",

        // Confirmations
        (Language::En, TextKey::ReloadConfirmTitle) => "Reload Page",
        (Language::Id, TextKey::ReloadConfirmTitle) => "Muat Ulang Halaman",
        (Language::En, TextKey::ReloadConfirmMessage) => "Are you sure you want to reload the current page?",
        (Language::Id, TextKey::ReloadConfirmMessage) => "Apakah Anda yakin ingin memuat ulang halaman ini?",
        (Language::En, TextKey::HomeConfirmTitle) => "Navigate Home",
        (Language::Id, TextKey::HomeConfirmTitle) => "Kembali ke Beranda",
        (Language::En, TextKey::HomeConfirmDefaultMessage) => "Do you want to navigate back to the start page?",
        (Language::Id, TextKey::HomeConfirmDefaultMessage) => "Apakah Anda ingin kembali ke halaman awal?",
        (Language::En, TextKey::QuitConfirmTitle) => "Quit Safe Exam Browser",
        (Language::Id, TextKey::QuitConfirmTitle) => "Keluar dari Safe Exam Browser",
        (Language::En, TextKey::QuitConfirmMessage) => "Are you sure you want to quit Safe Exam Browser?",
        (Language::Id, TextKey::QuitConfirmMessage) => "Apakah Anda yakin ingin keluar dari Safe Exam Browser?",
        (Language::En, TextKey::QuitPasswordTitle) => "Quit Password Required",
        (Language::Id, TextKey::QuitPasswordTitle) => "Kata Sandi Keluar Diperlukan",
        (Language::En, TextKey::QuitPasswordMessage) => "Please enter the quit password to exit Safe Exam Browser:",
        (Language::Id, TextKey::QuitPasswordMessage) => "Masukkan kata sandi keluar untuk menutup Safe Exam Browser:",

        // Load error
        (Language::En, TextKey::LoadErrorTitle) => "Load Error",
        (Language::Id, TextKey::LoadErrorTitle) => "Gagal Memuat",
        (Language::En, TextKey::LoadErrorHeading) => "The requested page could not be loaded.",
        (Language::Id, TextKey::LoadErrorHeading) => "Halaman yang diminta tidak dapat dimuat.",
        (Language::En, TextKey::LoadErrorBackButton) => "Back",
        (Language::Id, TextKey::LoadErrorBackButton) => "Kembali",

        // Verificator
        (Language::En, TextKey::VerificatorTitle) => "SEB Verificator",
        (Language::Id, TextKey::VerificatorTitle) => "Verifikator SEB",
        (Language::En, TextKey::VerificatorHeader) => "Safe Exam Browser Client Verification",
        (Language::Id, TextKey::VerificatorHeader) => "Verifikasi Klien Safe Exam Browser",
        (Language::En, TextKey::VerificatorConfigKey) => "Configuration Key (CK):",
        (Language::Id, TextKey::VerificatorConfigKey) => "Kunci Konfigurasi (CK):",
        (Language::En, TextKey::VerificatorBek) => "Browser Exam Key (BEK):",
        (Language::Id, TextKey::VerificatorBek) => "Kunci Ujian Browser (BEK):",

        // Proctoring disclaimer
        (Language::En, TextKey::ProctoringDisclaimerTitle) => "Proctoring Disclaimer",
        (Language::Id, TextKey::ProctoringDisclaimerTitle) => "Pemberitahuan Pengawasan Ujian",
        (Language::En, TextKey::ProctoringDisclaimerHeading) => "Remote Proctoring Will Be Activated",
        (Language::Id, TextKey::ProctoringDisclaimerHeading) => "Pengawasan Jarak Jauh Akan Diaktifkan",
        (Language::En, TextKey::ProctoringDisclaimerBody) => {
            "Proctoring will be activated for this exam session. Do you wish to continue?"
        }
        (Language::Id, TextKey::ProctoringDisclaimerBody) => {
            "Pengawasan ujian akan diaktifkan untuk sesi ini. Apakah Anda ingin melanjutkan?"
        }
        (Language::En, TextKey::ProctoringDisclaimerAccept) => "Confirm & Continue",
        (Language::Id, TextKey::ProctoringDisclaimerAccept) => "Setuju & Lanjutkan",
        (Language::En, TextKey::ProctoringDisclaimerCancel) => "Decline",
        (Language::Id, TextKey::ProctoringDisclaimerCancel) => "Tolak",

        // Action Center
        (Language::En, TextKey::ActionCenterWindowsHeader) => "Browser Windows",
        (Language::Id, TextKey::ActionCenterWindowsHeader) => "Jendela Browser",
        (Language::En, TextKey::ActionCenterAppsHeader) => "Permitted Applications",
        (Language::Id, TextKey::ActionCenterAppsHeader) => "Aplikasi Diizinkan",
        (Language::En, TextKey::ActionCenterAbout) => "About",
        (Language::Id, TextKey::ActionCenterAbout) => "Tentang",
        (Language::En, TextKey::ActionCenterLog) => "Log",
        (Language::Id, TextKey::ActionCenterLog) => "Log",
        (Language::En, TextKey::ActionCenterKeyboard) => "Keyboard",
        (Language::Id, TextKey::ActionCenterKeyboard) => "Papan Ketik",
        (Language::En, TextKey::ActionCenterNetwork) => "Network",
        (Language::Id, TextKey::ActionCenterNetwork) => "Jaringan",
        (Language::En, TextKey::ActionCenterAudio) => "Audio",
        (Language::Id, TextKey::ActionCenterAudio) => "Audio",
        (Language::En, TextKey::ActionCenterBattery) => "Battery",
        (Language::Id, TextKey::ActionCenterBattery) => "Baterai",
        (Language::En, TextKey::ActionCenterClock) => "Clock",
        (Language::Id, TextKey::ActionCenterClock) => "Jam",
        (Language::En, TextKey::ActionCenterRaiseHand) => "Raise Hand",
        (Language::Id, TextKey::ActionCenterRaiseHand) => "Angkat Tangan",
        (Language::En, TextKey::ActionCenterProctoring) => "Proctoring",
        (Language::Id, TextKey::ActionCenterProctoring) => "Pengawasan",
        (Language::En, TextKey::ActionCenterOsk) => "On-Screen KB",
        (Language::Id, TextKey::ActionCenterOsk) => "Keyboard Layar",
        (Language::En, TextKey::ActionCenterQuit) => "Quit",
        (Language::Id, TextKey::ActionCenterQuit) => "Keluar",

        // File dialog
        (Language::En, TextKey::FileDialogUploadSingle) => "Select File to Upload",
        (Language::Id, TextKey::FileDialogUploadSingle) => "Pilih File untuk Diunggah",
        (Language::En, TextKey::FileDialogUploadMultiple) => "Select Files to Upload",
        (Language::Id, TextKey::FileDialogUploadMultiple) => "Pilih Beberapa File untuk Diunggah",
        (Language::En, TextKey::FileDialogSaveDownload) => "Save Download",
        (Language::Id, TextKey::FileDialogSaveDownload) => "Simpan Unduhan",
        (Language::En, TextKey::FileDialogSelectButton) => "Select",
        (Language::Id, TextKey::FileDialogSelectButton) => "Pilih",
        (Language::En, TextKey::FileDialogSaveButton) => "Save",
        (Language::Id, TextKey::FileDialogSaveButton) => "Simpan",
        (Language::En, TextKey::FileDialogCancelButton) => "Cancel",
        (Language::Id, TextKey::FileDialogCancelButton) => "Batal",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn language_code_parsing_and_fallback() {
        assert_eq!(parse_language_code("id"), Language::Id);
        assert_eq!(parse_language_code("id_ID.UTF-8"), Language::Id);
        assert_eq!(parse_language_code("id-ID"), Language::Id);
        assert_eq!(parse_language_code("en_US.UTF-8"), Language::En);
        assert_eq!(parse_language_code("fr_FR"), Language::En);

        assert_eq!(tr_lang(Language::En, TextKey::MenuFindInPage), "Find in Page");
        assert_eq!(tr_lang(Language::Id, TextKey::MenuFindInPage), "Cari di Halaman");
        assert_eq!(tr_lang(Language::Id, TextKey::AppTitle), "Safe Exam Browser");
    }
}
