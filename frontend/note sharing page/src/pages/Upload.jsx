import React, { useState, useRef, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { UploadCloud, File, Info, CheckCircle2, AlertCircle, Lock } from 'lucide-react';
import { API_BASE, clearAuthSession, getAuthToken } from '../utils/api';
import {
  ALL_YEARS,
  SEMESTER_TO_YEAR,
  YEAR_TO_SEMESTERS,
  getRegulationOptions,
  getRegEndYear
} from '../utils/academics';
import './Pages.css';

const Upload = () => {
  const fileInputRef = useRef(null);
  const regulationOptions = useMemo(() => getRegulationOptions(), []);
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState('');
  const [year, setYear] = useState('');
  const [semester, setSemester] = useState('');
  const [dept, setDept] = useState('');
  const [regulation, setRegulation] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [isSuccess, setIsSuccess] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);

  const token = getAuthToken();

  const availableSemesters = useMemo(() => {
    if (year && YEAR_TO_SEMESTERS[year]) {
      return YEAR_TO_SEMESTERS[year];
    }
    return Object.keys(SEMESTER_TO_YEAR);
  }, [year]);

  const handleYearChange = (selectedYear) => {
    setYear(selectedYear);
    if (selectedYear === '1st Year') {
      setDept('Science and Humanities');
    } else if (dept === 'Science and Humanities') {
      setDept('');
    }
    if (semester && SEMESTER_TO_YEAR[semester] !== selectedYear) {
      setSemester('');
    }
  };

  const handleSemesterChange = (selectedSem) => {
    setSemester(selectedSem);
    const derivedYear = SEMESTER_TO_YEAR[selectedSem];
    if (derivedYear) {
      setYear(derivedYear);
      if (derivedYear === '1st Year') {
        setDept('Science and Humanities');
      } else if (dept === 'Science and Humanities') {
        setDept('');
      }
    }
  };

  const handleDeptChange = (selectedDept) => {
    setDept(selectedDept);
    if (selectedDept === 'Science and Humanities') {
      setYear('1st Year');
      if (semester && !YEAR_TO_SEMESTERS['1st Year'].includes(semester)) {
        setSemester('');
      }
    } else if (year === '1st Year') {
      setYear('2nd Year');
      if (semester && YEAR_TO_SEMESTERS['1st Year'].includes(semester)) {
        setSemester('');
      }
    }
  };

  const MAX_FILE_SIZE = 20 * 1024 * 1024; // 20 MB

  const validateAndSetFile = (selectedFile) => {
    if (!selectedFile) return;
    const name = selectedFile.name.toLowerCase();
    if (!name.endsWith('.pdf') && !name.endsWith('.zip')) {
      setMessage('Only PDF and ZIP files are allowed.');
      setIsSuccess(false);
      return;
    }

    if (selectedFile.size > MAX_FILE_SIZE) {
      setMessage('File exceeds 20MB limit. Please compress it or try a ZIP file.');
      setIsSuccess(false);
      return;
    }

    setFile(selectedFile);
    setMessage('');
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      validateAndSetFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const handleUpload = (e) => {
    e.preventDefault();
    const activeToken = getAuthToken();

    if (!activeToken) {
      setMessage('You must be logged in to upload files.');
      setIsSuccess(false);
      return;
    }

    if (!file) {
      setMessage('Please select a file to upload.');
      setIsSuccess(false);
      return;
    }

    if (!year || !semester) {
      setMessage('Please select both Year of Study and Semester.');
      setIsSuccess(false);
      return;
    }

    if (!dept) {
      setMessage('Please select the Department.');
      setIsSuccess(false);
      return;
    }

    if (!regulation) {
      setMessage('Please select the Regulation year.');
      setIsSuccess(false);
      return;
    }

    setIsSubmitting(true);
    setUploadProgress(0);
    setMessage('');

    const formData = new FormData();
    formData.append('file', file);
    formData.append('title', title);
    formData.append('year', year);
    formData.append('semester', semester);
    formData.append('dept', dept);
    formData.append('regulation', regulation);
    formData.append('subject', subject);

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/api/upload`);
    xhr.setRequestHeader('Authorization', `Bearer ${activeToken}`);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        setUploadProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || '{}');
      } catch {
        data = {};
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        setMessage('Notes uploaded and shared successfully!');
        setIsSuccess(true);
        setFile(null);
        setTitle('');
        setYear('');
        setSemester('');
        setDept('');
        setRegulation('');
        setSubject('');
        if (fileInputRef.current) {
          fileInputRef.current.value = '';
        }
      } else {
        if (xhr.status === 401) {
          clearAuthSession();
        }
        setMessage(data.message || 'Upload failed.');
        setIsSuccess(false);
      }
      setIsSubmitting(false);
      setUploadProgress(0);
    };

    xhr.onerror = () => {
      setMessage('Error connecting to server. Please try again.');
      setIsSuccess(false);
      setIsSubmitting(false);
      setUploadProgress(0);
    };

    xhr.send(formData);
  };

  if (!token) {
    return (
      <div className="container py-12 page-fade-in flex justify-center">
        <div className="upload-container glass-card text-center" style={{ maxWidth: '540px' }}>
          <div
            style={{
              width: '64px',
              height: '64px',
              borderRadius: '50%',
              backgroundColor: 'var(--primary-light)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              margin: '0 auto 1.25rem'
            }}
          >
            <Lock size={28} color="var(--primary)" />
          </div>
          <h1 className="mb-2">Log In to Upload Notes</h1>
          <p className="text-secondary mb-6">
            Only authenticated RMKEC students can upload notes. Sign in with your college email to share materials with peers.
          </p>
          <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', flexWrap: 'wrap' }}>
            <Link to="/login" className="btn btn-primary btn-lg">Log In</Link>
            <Link to="/signup" className="btn btn-outline btn-lg">Create Account</Link>
          </div>
        </div>
      </div>
    );
  }

  const endYear = getRegEndYear(regulation);

  return (
    <div className="container py-12 page-fade-in flex justify-center">
      <div className="upload-container glass-card">
        <h1 className="mb-2">Upload Lecture Notes</h1>
        <p className="text-secondary mb-8">Share your study materials segregated by year, semester, department, and regulation.</p>

        {message && (
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            padding: '0.75rem 1rem',
            borderRadius: 'var(--radius-md)',
            marginBottom: '1.5rem',
            backgroundColor: isSuccess ? '#DEF7EC' : '#FDE8E8',
            color: isSuccess ? '#03543F' : '#9B1C1C'
          }}>
            {isSuccess ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
            <span>{message}</span>
          </div>
        )}

        <form onSubmit={handleUpload}>
          {/* Dropzone */}
          <div
            className="upload-dropzone mb-8 text-center"
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            style={{
              border: isDragging ? '2px dashed var(--primary)' : '2px dashed #CBD5E1',
              backgroundColor: isDragging ? 'var(--primary-light)' : '#F8FAFC'
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.zip"
              aria-label="Choose PDF or ZIP file to upload"
              onChange={handleFileChange}
              style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%', opacity: 0, cursor: 'pointer' }}
            />
            {file ? (
              <>
                <File size={48} color="var(--primary)" style={{ margin: '0 auto 1rem auto' }} />
                <h3 className="mb-2">{file.name}</h3>
                <p className="text-secondary text-sm">{(file.size / (1024 * 1024)).toFixed(2)} MB • Click or drop to replace</p>
              </>
            ) : (
              <>
                <UploadCloud size={48} color="var(--primary)" style={{ margin: '0 auto 1rem auto' }} />
                <h3 className="mb-2">Drag and drop file here, or click to browse</h3>
                <p className="text-secondary mb-4">Select lecture notes from your computer</p>
                <p className="text-secondary text-sm">Supported formats: PDF, ZIP (Max 20MB)</p>
              </>
            )}
          </div>

          {/* Note Title */}
          <div className="input-group">
            <label htmlFor="title">Note Title</label>
            <input
              type="text"
              id="title"
              className="input"
              placeholder="e.g. Complete Unit 1 to 5 Graph Theory Notes"
              required
              value={title}
              onChange={e => setTitle(e.target.value)}
            />
          </div>

          {/* Year & Semester Grid */}
          <div className="grid-2 gap-4 mb-4">
            <div className="input-group">
              <label htmlFor="year">Year of Study</label>
              <select
                id="year"
                className="input"
                required
                value={year}
                onChange={e => handleYearChange(e.target.value)}
              >
                <option value="" disabled>Select Year</option>
                {ALL_YEARS.map(yr => (
                  <option key={yr} value={yr}>
                    {yr === '1st Year' ? '1st Year (Common Foundation)' : yr}
                  </option>
                ))}
              </select>
            </div>

            <div className="input-group">
              <label htmlFor="semester">Semester</label>
              <select
                id="semester"
                className="input"
                required
                value={semester}
                onChange={e => handleSemesterChange(e.target.value)}
              >
                <option value="" disabled>Select Semester</option>
                {availableSemesters.map(sem => (
                  <option key={sem} value={sem}>{sem}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Department & Regulation Grid */}
          <div className="grid-2 gap-4 mb-4">
            <div className="input-group">
              <label htmlFor="dept">Department</label>
              <select
                id="dept"
                className="input"
                required
                value={dept}
                onChange={e => handleDeptChange(e.target.value)}
                disabled={year === '1st Year'}
              >
                <option value="" disabled>Select department</option>
                {year === '1st Year' ? (
                  <option value="Science and Humanities">Science and Humanities</option>
                ) : (
                  <>
                    <option value="Information Technology">Information Technology</option>
                    <option value="Computer Science and Business Systems">Computer Science and Business Systems</option>
                    <option value="Computer Science and Design">Computer Science and Design</option>
                    <option value="Electronics and Communication">Electronics and Communication</option>
                    <option value="Electronics and Electrical">Electronics and Electrical</option>
                    <option value="Mechanical">Mechanical</option>
                    <option value="Civil">Civil</option>
                    <option value="Science and Humanities">Science and Humanities</option>
                    <option value="ECE(ACT)">ECE(ACT)</option>
                    <option value="ECE(VLSI)">ECE(VLSI)</option>
                  </>
                )}
              </select>
            </div>

            <div className="input-group">
              <label htmlFor="regulation">Regulation</label>
              <select
                id="regulation"
                className="input"
                required
                value={regulation}
                onChange={e => setRegulation(e.target.value)}
              >
                <option value="" disabled>Select Regulation (e.g. 2024)</option>
                {regulationOptions.map(reg => (
                  <option key={reg} value={reg}>
                    {reg} Regulation (Live till {Number(reg) + 5})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {year === '1st Year' && (
            <p className="text-secondary text-sm mb-4" style={{ color: '#2563EB' }}>
              All 1st-year courses (Sem 1 &amp; Sem 2) across branches belong to Science and Humanities.
            </p>
          )}

          {/* Subject Code / Name */}
          <div className="input-group">
            <label htmlFor="subject">Subject Code &amp; Name</label>
            <input
              type="text"
              id="subject"
              className="input"
              placeholder="e.g. IT8302 / Data Structures or PH3151 / Engineering Physics"
              required
              value={subject}
              onChange={e => setSubject(e.target.value)}
            />
          </div>

          <div className="info-box bg-surface mb-6 p-4 rounded flex gap-4 items-center" style={{ backgroundColor: '#EDF2F7', borderRadius: 'var(--radius-md)', padding: '1rem' }}>
            <Info size={24} color="#3182CE" style={{ flexShrink: 0 }} />
            <p className="text-sm text-secondary" style={{ margin: 0 }}>
              {endYear
                ? `${regulation} Regulation notes stay live through Dec ${endYear} (5 years) so two batches and arrear students can use them before automatic termination.`
                : 'Notes stay live for 5 years from their regulation year so two batches and arrear students can access them before automatic termination.'}
            </p>
          </div>

          {isSubmitting && (
            <div style={{ marginBottom: '1rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: '0.35rem', color: 'var(--text-secondary)' }}>
                <span>Uploading file...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div style={{ width: '100%', height: '8px', backgroundColor: '#E5E7EB', borderRadius: '9999px', overflow: 'hidden' }}>
                <div style={{ width: `${uploadProgress}%`, height: '100%', backgroundColor: 'var(--primary)', transition: 'width 0.15s ease' }} />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="btn btn-primary btn-lg w-full"
          >
            {isSubmitting ? `Uploading (${uploadProgress}%)...` : 'Share Notes'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default Upload;
