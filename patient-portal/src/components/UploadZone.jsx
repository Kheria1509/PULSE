import { useState, useRef } from 'react';
import { useDropzone } from 'react-dropzone';
import { uploadDocument } from '../api';
import './UploadZone.css';

export default function UploadZone({ sessionId, patientId, token, onUploaded }) {
  const [uploads, setUploads] = useState([]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: {
      'application/pdf': ['.pdf'],
      'image/*': ['.jpg', '.jpeg', '.png', '.webp'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    },
    onDrop: handleDrop,
    maxSize: 10 * 1024 * 1024, // 10 MB
  });

  async function handleDrop(accepted) {
    for (const file of accepted) {
      const id = crypto.randomUUID();
      setUploads(prev => [...prev, { id, name: file.name, status: 'uploading' }]);
      try {
        await uploadDocument(sessionId, patientId, file, token);
        setUploads(prev =>
          prev.map(u => u.id === id ? { ...u, status: 'done' } : u)
        );
        onUploaded?.(file.name);
      } catch {
        setUploads(prev =>
          prev.map(u => u.id === id ? { ...u, status: 'error' } : u)
        );
      }
    }
  }

  return (
    <div className="upload-zone-wrap">
      <div
        {...getRootProps()}
        className={`upload-dropzone ${isDragActive ? 'drag-active' : ''}`}
        id="document-upload-zone"
      >
        <input {...getInputProps()} />
        <div className="upload-icon">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
            <path d="M14 18V8M14 8l-4 4M14 8l4 4" stroke="#3b82f6"
              strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M5 20h18" stroke="#3b82f6" strokeWidth="1.5" strokeLinecap="round"/>
          </svg>
        </div>
        <div className="upload-text">
          {isDragActive
            ? 'Drop your files here'
            : 'Upload prescriptions, lab reports, scan images'}
        </div>
        <div className="upload-subtext">PDF · JPG · PNG · DOCX — max 10 MB</div>
      </div>

      {uploads.length > 0 && (
        <div className="upload-list">
          {uploads.map(u => (
            <div key={u.id} className={`upload-item upload-item--${u.status}`}>
              <div className="upload-item-icon">
                {u.status === 'uploading' && (
                  <span className="flex gap-2">
                    <span className="typing-dot"/><span className="typing-dot"/><span className="typing-dot"/>
                  </span>
                )}
                {u.status === 'done'  && <span className="upload-check">✓</span>}
                {u.status === 'error' && <span className="upload-x">✕</span>}
              </div>
              <span className="upload-filename">{u.name}</span>
              <span className="upload-status-label">
                {u.status === 'uploading' && 'Processing…'}
                {u.status === 'done'      && 'Extracted'}
                {u.status === 'error'     && 'Failed'}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
