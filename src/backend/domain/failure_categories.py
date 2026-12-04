"""Stable failure categories, audited against the pre-keyed application messages."""

# Message identity is separate from the legacy category used by jobs and history.
CATEGORY_CODES = {
    "container_incompatible": {
        "media_copy_incompatible",
    },
    "encoding_error": {
        "data_encoding_read",
        "data_encoding_write",
    },
    "engine_missing": {
        "engine_start_failed",
        "hint_component_mac",
        "hint_component_windows",
        "ocr_engine_missing",
        "office_engine_missing",
        "result_file_missing",
        "target_media_engine_missing",
    },
    "limit_exceeded": {
        "archive_combined_limit",
        "archive_extract_limit",
        "archive_files_limit",
        "archive_member_limit",
        "archive_names_limit",
        "archive_path_limit",
        "data_cells_limit",
        "data_export_limit",
        "data_rows_limit",
        "data_table_limit",
        "document_expanded_limit",
        "image_frames_limit",
        "image_frames_pixels",
        "image_input_pixels",
        "pdf_merge_limit",
        "pdf_page_pixels",
        "photo_icc_limit",
        "raw_size_limit",
        "raw_thumbnail_limit",
        "result_name_conflict",
        "svg_size_limit",
    },
    "no_audio": {
        "media_audio_missing",
    },
    "ocr_failed": {
        "ocr_disabled",
        "ocr_file_failed",
        "ocr_options_invalid",
        "ocr_output_missing",
        "ocr_page_failed",
        "ocr_pdf_page_limit",
        "ocr_scan_failed",
        "ocr_text_missing",
        "pdf_ocr_required",
        "pdf_searchable_ocr_missing",
        "pdf_searchable_pixels",
    },
    "password_protected": {
        "archive_links_password",
        "archive_password",
        "archive_read_protected",
        "archive_remove_links_password",
        "archive_remove_password",
        "ebook_read_failed",
        "office_output_missing",
        "pdf_password",
        "preview_read_failed",
        "sheet_read_failed",
    },
    "sheet_missing": {
        "data_sheet_missing",
    },
    "source_changed": {
        "native_source_changed",
        "native_source_unavailable",
        "preview_source_changed",
    },
    "timeout": {
        "engine_process_timeout",
        "progress_stalled",
        "worker_input_timeout",
    },
}

ERROR_CATEGORIES = {code: category for category, codes in CATEGORY_CODES.items() for code in codes}

# Installation guidance is already a concrete action for the current platform.
MESSAGE_AS_ACTION = {"hint_component_windows", "hint_component_mac", "ocr_engine_missing"}
