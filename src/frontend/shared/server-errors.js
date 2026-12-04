import {MessageError, errorText} from './i18n.js';

// Only explicitly supported server codes become localizable messages.
const messages = Object.freeze({
  sqlite_invalid:'server.sqliteInvalid',
  sqlite_wal:'server.sqliteWal',
  sqlite_read:'server.sqliteRead',
  sqlite_empty:'server.sqliteEmpty',
  sqlite_limit:'server.sqliteLimit',
  sqlite_table_missing:'server.sqliteTableMissing',
  sqlite_selection:'server.sqliteSelection',
  sqlite_output:'server.sqliteOutput',
  sqlite_value:'server.sqliteValue',
  sqlite_write:'server.sqliteWrite',
  sqlite_excel_value:'server.sqliteExcelValue',
  warning_sqlite_tables:'database.exportWarning',
  pdf_pages_limit:'server.pdfPagesLimit',
  ocr_text_missing:'server.ocrTextMissing',
  ocr_options_invalid:'server.ocrOptionsInvalid',
  ocr_pdf_page_invalid:'server.ocrPdfPageInvalid',
  ocr_pdf_page_limit:'server.ocrPdfPageLimit',
  ocr_page_failed:'server.ocrPageFailed',
  pdf_password:'server.pdfPassword',
  pdf_ocr_required:'server.pdfOcrRequired',
  ocr_disabled:'server.ocrDisabled',
  ocr_output_missing:'server.ocrOutputMissing',
  ocr_file_failed:'server.ocrFileFailed',
  pdf_empty:'server.pdfEmpty',
  pdf_page_pixels:'server.pdfPagePixels',
  pdf_searchable_ocr_missing:'server.pdfSearchableOcrMissing',
  pdf_page_list_invalid:'server.pdfPageListInvalid',
  pdf_searchable_pixels:'server.pdfSearchablePixels',
  pdf_word_output_missing:'server.pdfWordOutputMissing',
  target_media_engine_missing:'server.targetMediaEngineMissing',
  target_media_duration_missing:'server.targetMediaDurationMissing',
  target_image_static:'server.targetImageStatic',
  worker_result_missing:'server.workerResultMissing',
  worker_failures_invalid:'server.workerFailuresInvalid',
  worker_paths_invalid:'server.workerPathsInvalid',
  worker_order_invalid:'server.workerOrderInvalid',
  worker_final_index_invalid:'server.workerFinalIndexInvalid',
  worker_index_invalid:'server.workerIndexInvalid',
  ocr_engine_missing:'server.ocrEngineMissing',
  ocr_scan_failed:'server.ocrScanFailed',
  pdf_pages_range:'server.pdfPagesRange',
  pdf_merge_limit:'server.pdfMergeLimit',
  worker_input_timeout:'server.workerInputTimeout',

  media_copy_incompatible:'server.mediaCopyIncompatible',
  media_read_failed:'server.mediaReadFailed',
  engine_process_failed:'server.engineProcessFailed',
  engine_start_failed:'server.engineStartFailed',
  media_audio_missing:'server.mediaAudioMissing',
  ebook_read_failed:'server.ebookReadFailed',
  ebook_drm:'server.ebookDrm',
  document_expanded_limit:'server.documentExpandedLimit',
  office_output_missing:'server.officeOutputMissing',
  office_engine_missing:'server.officeEngineMissing',
  engine_process_timeout:'server.engineProcessTimeout',
  document_pages_limit:'server.documentPagesLimit',

  data_encoding_read:'server.dataEncodingRead',
  data_table_limit:'server.dataTableLimit',
  data_empty:'server.dataEmpty',
  data_json_array:'server.dataJsonArray',
  data_rows_limit:'server.dataRowsLimit',
  data_cells_limit:'server.dataCellsLimit',
  data_json_row_types:'server.dataJsonRowTypes',
  data_encoding_write:'server.dataEncodingWrite',
  data_export_limit:'server.dataExportLimit',
  image_input_pixels:'server.imageInputPixels',
  image_frames_pixels:'server.imageFramesPixels',
  photo_icc_limit:'server.photoIccLimit',
  photo_icc_invalid:'server.photoIccInvalid',
  photo_icc_mismatch:'server.photoIccMismatch',
  photo_exif_invalid:'server.photoExifInvalid',
  photo_icc_missing:'server.photoIccMissing',
  photo_srgb_failed:'server.photoSrgbFailed',
  svg_root_missing:'server.svgRootMissing',
  svg_size_limit:'server.svgSizeLimit',
  svg_external_styles:'server.svgExternalStyles',
  raw_size_limit:'server.rawSizeLimit',
  svg_external_image:'server.svgExternalImage',
  raw_thumbnail_missing:'server.rawThumbnailMissing',
  raw_thumbnail_format:'server.rawThumbnailFormat',
  raw_thumbnail_limit:'server.rawThumbnailLimit',
  data_sheet_missing:'server.dataSheetMissing',
  image_frames_limit:'server.imageFramesLimit',

  archive_selection_invalid:'server.archiveSelectionInvalid',
  archive_selection_empty:'server.archiveSelectionEmpty',
  archive_entry_size_invalid:'server.archiveEntrySizeInvalid',
  archive_path_limit:'server.archivePathLimit',
  archive_entries_invalid:'server.archiveEntriesInvalid',
  archive_expanded_limit:'server.archiveExpandedLimit',
  archive_read_protected:'server.archiveReadProtected',
  archive_links_password:'server.archiveLinksPassword',
  archive_password:'server.archivePassword',
  archive_special_files:'server.archiveSpecialFiles',
  archive_read_failed:'server.archiveReadFailed',
  archive_expanded_file_limit:'server.archiveExpandedFileLimit',
  preview_page_zoom_invalid:'server.previewPageZoomInvalid',
  preview_file_limit:'server.previewFileLimit',
  preview_saved_limit:'server.previewSavedLimit',
  image_pixels_limit:'server.imagePixelsLimit',
  preview_read_failed:'server.previewReadFailed',
  preview_source_changed:'server.previewSourceChanged',
  preview_pixels_limit:'server.previewPixelsLimit',
  preview_page_missing:'server.previewPageMissing',
  pdf_page_size_invalid:'server.pdfPageSizeInvalid',
  preset_name_exists:'server.presetNameExists',
  preset_limit:'server.presetLimit',
  preset_read_failed:'server.presetReadFailed',
  retry_unavailable:'server.retryUnavailable',
  retry_files_invalid:'server.retryFilesInvalid',
  download_unavailable:'server.downloadUnavailable',
  delete_wait_job:'server.deleteWaitJob',
  delete_wait_download:'server.deleteWaitDownload',
  queue_closing:'server.queueClosing',
  queue_full:'server.queueFull',
  job_already_finished:'server.jobAlreadyFinished',
  task_cancelled:'server.taskCancelled',
  engine_empty_file:'server.engineEmptyFile',
  progress_stalled:'server.progressStalled',
  archive_unsafe_path:'server.archiveUnsafePath',
  archive_empty:'server.archiveEmpty',
  archive_names_limit:'server.archiveNamesLimit',
  archive_extract_limit:'server.archiveExtractLimit',
  archive_files_limit:'server.archiveFilesLimit',
  archive_remove_links_password:'server.archiveRemoveLinksPassword',
  archive_remove_password:'server.archiveRemovePassword',
  archive_combined_limit:'server.archiveCombinedLimit',
  archive_member_limit:'server.archiveMemberLimit',
  archive_remove_links:'server.archiveRemoveLinks',
  archive_tar_failed:'server.archiveTarFailed',
  archive_regular_entries:'server.archiveRegularEntries',
  archive_no_files:'server.archiveNoFiles',
  compression_animated_png:'server.compressionAnimatedPng',
  preview_pdf_pages_limit:'server.previewPdfPagesLimit',
  job_transition_invalid:'server.jobTransitionInvalid',
  preset_already_deleted:'server.presetAlreadyDeleted',

  native_extension_required:'server.nativeExtensionRequired',
  native_file_list_full:'server.nativeFileListFull',
  native_file_unselected:'server.nativeFileUnselected',
  native_preview_limit:'server.nativePreviewLimit',
  native_archive_limit:'server.nativeArchiveLimit',
  native_editor_result_invalid:'server.nativeEditorResultInvalid',
  native_editor_save_failed:'server.nativeEditorSaveFailed',
  native_file_count:'server.nativeFileCount',
  result_folder_invalid:'server.resultFolderInvalid',
  result_autosave_invalid:'server.resultAutosaveInvalid',
  result_job_invalid:'server.resultJobInvalid',
  result_expired:'server.resultExpired',
  result_name_conflict:'server.resultNameConflict',
  result_file_missing:'server.resultFileMissing',
  result_jobs_invalid:'server.resultJobsInvalid',
  result_file_invalid:'server.resultFileInvalid',
  native_regular_file:'server.nativeRegularFile',
  native_source_unavailable:'server.nativeSourceUnavailable',
  native_source_changed:'server.nativeSourceChanged',
  native_total_limit:'server.nativeTotalLimit',
  native_result_space:'server.nativeResultSpace',
  native_file_limit:'server.nativeFileLimit',
  native_named_file_limit:'server.nativeNamedFileLimit',
  native_file_missing:'server.nativeFileMissing',
  native_file_rejected:'server.nativeFileRejected',
  result_save_failed:'server.resultSaveFailed',

  local_origin_required:'server.localOriginRequired',
  request_size_invalid:'server.requestSizeInvalid',
  content_length_required:'server.contentLengthRequired',
  request_upload_limit:'server.requestUploadLimit',

  scan_settings_invalid:'server.scanSettingsInvalid',
  file_empty:'server.fileEmpty',
  file_upload_limit:'server.fileUploadLimit',
  sheet_upload_limit:'server.sheetUploadLimit',
  sheet_xlsx_only:'server.sheetXlsxOnly',
  sheet_read_failed:'server.sheetReadFailed',
  preview_upload_limit:'server.previewUploadLimit',
  preview_types:'server.previewTypes',
  archive_upload_limit:'server.archiveUploadLimit',
  result_not_ready:'server.resultNotReady',
  result_not_found:'server.resultNotFound',
  original_not_found:'server.originalNotFound',
  comparison_types:'server.comparisonTypes',
  zip_prepare_failed:'server.zipPrepareFailed',
  original_unavailable:'server.originalUnavailable',
  original_cleaned:'server.originalCleaned',
  job_not_found:'server.jobNotFound',
  conversion_settings_invalid:'server.conversionSettingsInvalid',
  batch_upload_limit:'server.batchUploadLimit',
  image_editor_types:'server.imageEditorTypes',
  image_editor_bytes:'server.imageEditorBytes',
  image_editor_failed:'server.imageEditorFailed',
  image_editor_pixels:'server.imageEditorPixels',
  image_editor_frames:'server.imageEditorFrames',
  scan_bytes:'server.scanBytes',
  scan_invalid:'server.scanInvalid',
  scan_result_bytes:'server.scanResultBytes',
  scan_failed:'server.scanFailed',
  scan_frames_pixels:'server.scanFramesPixels',
  scan_rotated_pixels:'server.scanRotatedPixels',
  filename_invalid:'server.filenameInvalid',
  native_check_parameters:'server.nativeCheckParameters',
  filename_format_unknown:'server.filenameFormatUnknown',
  filename_empty:'server.filenameEmpty',

  component_ocr:'server.componentOcr',
  component_media:'server.componentMedia',
  component_markup:'server.componentMarkup',
  component_ebooks:'server.componentEbooks',
  hint_component_windows:'server.hintComponentWindows',
  hint_component_mac:'server.hintComponentMac',
  hint_libreoffice:'server.hintLibreoffice',
  hint_dependencies:'server.hintDependencies',
  engine_ocr_name:'server.engineOcrName',
  scan_angle_uncertain:'server.scanAngleUncertain',
  scan_text_not_found:'server.scanTextNotFound',

  warning_document_layout:'server.warningDocumentLayout',
  warning_svg_raster:'server.warningSvgRaster',
  warning_office_layout:'server.warningOfficeLayout',
  warning_pdf_word:'server.warningPdfWord',
  warning_ocr_review:'server.warningOcrReview',
  warning_sheet_values:'server.warningSheetValues',
  warning_first_frame:'server.warningFirstFrame',
  warning_total_unmet:'server.warningTotalUnmet',
  warning_fast_ocr:'server.warningFastOcr',
  warning_image_compression:'server.warningImageCompression',
  warning_media_compression:'server.warningMediaCompression',
  warning_original_kept:'server.warningOriginalKept',
  warning_frame_profiles:'server.warningFrameProfiles',
  warning_container_fallback:'server.warningContainerFallback',
  warning_media_streams:'server.warningMediaStreams',
  warning_first_video:'server.warningFirstVideo',
  warning_hardware_unavailable:'server.warningHardwareUnavailable',
  warning_hardware_failed:'server.warningHardwareFailed',
  warning_pdf_searchable:'server.warningPdfSearchable',
  warning_pdf_edit:'server.warningPdfEdit',
  warning_srgb_conversion:'server.warningSrgbConversion',
  warning_icc_unsupported:'server.warningIccUnsupported',
  warning_exif_unsupported:'server.warningExifUnsupported',
  warning_image_resized:'server.warningImageResized',
  warning_media_target:'server.warningMediaTarget',
  warning_image_target:'server.warningImageTarget',
  warning_target_unmet:'server.warningTargetUnmet',

  progress_pdf_analyze_page:'server.progressPdfAnalyzePage',
  progress_pdf_structure:'server.progressPdfStructure',
  progress_word_pages:'server.progressWordPages',
  progress_pdf_parse_page:'server.progressPdfParsePage',
  progress_word_page:'server.progressWordPage',
  progress_ocr_page:'server.progressOcrPage',
  progress_pdf_restored:'server.progressPdfRestored',
  progress_pdf_recognized:'server.progressPdfRecognized',
  progress_ocr_image:'server.progressOcrImage',
  progress_images_recognized:'server.progressImagesRecognized',

  progress_book:'server.progressBook',
  progress_archive_read:'server.progressArchiveRead',
  progress_archive_pack:'server.progressArchivePack',
  progress_pdf_layout:'server.progressPdfLayout',
  progress_pdf_layout_page:'server.progressPdfLayoutPage',
  progress_document_read:'server.progressDocumentRead',
  progress_document_write:'server.progressDocumentWrite',
  progress_media_duration:'server.progressMediaDuration',
  progress_media_processed:'server.progressMediaProcessed',
  progress_media_processing:'server.progressMediaProcessing',
  progress_media_start:'server.progressMediaStart',
  progress_media_copy:'server.progressMediaCopy',
  progress_media_copied:'server.progressMediaCopied',
  progress_encoder_check:'server.progressEncoderCheck',
  progress_video_encode:'server.progressVideoEncode',
  progress_media_encode:'server.progressMediaEncode',
  progress_cpu_retry:'server.progressCpuRetry',
  progress_media_done:'server.progressMediaDone',
  progress_pdf_page:'server.progressPdfPage',
  progress_pdf_pages_done:'server.progressPdfPagesDone',
  progress_pdf_ocr_page:'server.progressPdfOcrPage',
  progress_pdf_prepare_page:'server.progressPdfPreparePage',
  progress_raw:'server.progressRaw',
  progress_image_trial:'server.progressImageTrial',
  progress_bitrate_trial:'server.progressBitrateTrial',

  job_queued:'server.jobQueued',
  job_preparing:'server.jobPreparing',
  job_file_progress:'server.jobFileProgress',
  job_merging:'server.jobMerging',
  job_partial:'server.jobPartial',
  job_done:'server.jobDone',
  job_failed:'server.jobFailed',
  job_saving:'server.jobSaving',
  job_cancelled:'server.jobCancelled',
  job_cancelling:'server.jobCancelling',
  job_interrupted:'server.jobInterrupted',
  input_queued:'server.inputQueued',
  input_reading:'server.inputReading',
  input_converted:'server.inputConverted',
  input_done:'server.inputDone',
  input_cancelled:'server.inputCancelled',
  input_skipped:'server.inputSkipped',
  input_cancelled_unsaved:'server.inputCancelledUnsaved',
  input_unsaved:'server.inputUnsaved',
  failure_invalid_file:'server.failureInvalidFile',
  failure_access_denied:'server.failureAccessDenied',
  failure_disk_full:'server.failureDiskFull',
  advice_conversion_failed:'server.adviceConversionFailed',
  advice_invalid_file:'server.adviceInvalidFile',
  advice_password_protected:'server.advicePasswordProtected',
  advice_encoding_error:'server.adviceEncodingError',
  advice_source_changed:'server.adviceSourceChanged',
  advice_sheet_missing:'server.adviceSheetMissing',
  advice_ocr_failed:'server.adviceOcrFailed',
  advice_engine_missing:'server.adviceEngineMissing',
  advice_no_audio:'server.adviceNoAudio',
  advice_container_incompatible:'server.adviceContainerIncompatible',
  advice_timeout:'server.adviceTimeout',
  advice_limit_exceeded:'server.adviceLimitExceeded',
  advice_access_denied:'server.adviceAccessDenied',
  advice_disk_full:'server.adviceDiskFull',
  advice_interrupted:'server.adviceInterrupted',

  unsupported_conversion:'server.unsupportedConversion',
  preparation_engine_missing:'server.engineMissing',
  file_count:'server.fileCount',
  unknown_target:'server.unknownTarget',
  file_settings_mismatch:'server.fileSettingsMismatch',
  merge_pdf_only:'server.mergePdfOnly',
  pdf_editor_input:'server.pdfEditorInput',
  pdf_pages_empty:'server.pdfPagesEmpty',
  compression_total_minimum:'server.compressionTotalMinimum',
  unsupported_operation:'server.unsupportedOperation',
});

export function messageError(info, fallback = '') {
  const key = info && Object.hasOwn(messages, info.code) ? messages[info.code] : null;
  if (key && info.parameters && typeof info.parameters === 'object' && !Array.isArray(info.parameters)) {
    try {
      const parameters = {...info.parameters};
      if (['job_file_progress','native_file_rejected'].includes(info.code) && parameters.detail_info && Object.hasOwn(parameters,'detail')) {
        parameters.detail = messageError(parameters.detail_info, parameters.detail);
      }
      if (['preparation_engine_missing','ocr_engine_missing'].includes(info.code)) {
        if (Object.hasOwn(parameters,'engine')) parameters.engine = messageError(parameters.engine_info, parameters.engine);
        if (Object.hasOwn(parameters,'hint')) parameters.hint = messageError(parameters.hint_info, parameters.hint);
      }
      if (['hint_component_mac','hint_component_windows'].includes(info.code) && Object.hasOwn(parameters,'component')) {
        parameters.component = messageError(parameters.component_info, parameters.component);
      }
      return new MessageError(key, parameters);
    }
    catch { /* Older/malformed payload: keep the supplied legacy detail. */ }
  }
  return new Error(fallback || '');
}

export function serverText(info, fallback, language) {
  return errorText(messageError(info, fallback), language);
}

export function serverError(body, fallback = '') {
  return messageError(body?.error_info, typeof body?.detail === 'string' ? body.detail
    : typeof body?.error === 'string' ? body.error : fallback);
}

export function warningErrors(job) {
  const details = new Map();
  for (const entry of job.warning_details || []) {
    if (entry && Number.isInteger(entry.warning_index) && !details.has(entry.warning_index)) {
      details.set(entry.warning_index, entry);
    }
  }
  return (job.warnings || []).map((message, index) => {
    const entry = details.get(index);
    // Pair metadata with its legacy row; never interpret a string as a message key.
    return messageError(entry?.message === message ? entry.message_info : null, message);
  });
}

export function serverWarnings(job) {
  return warningErrors(job).map(error => errorText(error));
}

function intakeErrors(result) {
  const details = new Map((result.error_details || []).filter(entry=>entry && Number.isInteger(entry.error_index))
    .map(entry=>[entry.error_index, entry]));
  return (result.errors || []).map((message,index)=>{
    const entry = details.get(index);
    return messageError(entry?.message === message ? entry.message_info : null, message);
  });
}

export function intakeMessages(result) {
  return intakeErrors(result).map(error=>error instanceof MessageError
    ? {key:error.messageKey, parameters:error.parameters} : error.message);
}

export function intakeError(result) {
  return intakeErrors(result).reduce((first,second)=>first === null ? second
    : new MessageError('messages.joinLines',{first,second}), null);
}
