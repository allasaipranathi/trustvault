import {
  FileArchive,
  FileCheck2,
  FileImage,
  FileSpreadsheet,
  FileText,
} from 'lucide-react';

/**
 * Renders a distinct Lucide icon and glowing dark-theme surface per file type.
 * Supports PDF, DOCX, XLSX, PNG, JPG/JPEG, and ZIP.
 */
export function FileTypeIcon({ fileType = '' }) {
  const normalized = fileType.toUpperCase();

  let Icon = FileText;
  let toneClass = 'tv-file-cell__icon--pdf';

  if (normalized === 'ZIP') {
    Icon = FileArchive;
    toneClass = 'tv-file-cell__icon--zip';
  } else if (normalized === 'XLSX' || normalized === 'CSV') {
    Icon = FileSpreadsheet;
    toneClass = 'tv-file-cell__icon--sheet';
  } else if (normalized === 'DOCX' || normalized === 'DOC') {
    Icon = FileCheck2;
    toneClass = 'tv-file-cell__icon--doc';
  } else if (normalized === 'PNG' || normalized === 'JPG' || normalized === 'JPEG') {
    Icon = FileImage;
    toneClass = 'tv-file-cell__icon--image';
  }

  return (
    <span className={`tv-file-cell__icon ${toneClass}`} aria-hidden="true">
      <Icon size={18} strokeWidth={2} />
    </span>
  );
}
