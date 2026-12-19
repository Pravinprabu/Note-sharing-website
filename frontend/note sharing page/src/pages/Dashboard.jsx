import React, { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { Search, Filter, BookOpen, Star, Download, Heart, Eye, UserPlus, UserCheck, Sparkles, GraduationCap, AlertCircle, X } from 'lucide-react';
import { apiFetch, getAuthToken, getStoredUser, API_BASE } from '../utils/api';
import {
  SEMESTER_TO_YEAR,
  YEAR_TO_SEMESTERS,
  getRegulationOptions,
  getSemestersForSelection
} from '../utils/academics';
import RegulationNotice from '../components/RegulationNotice';
import './Dashboard.css';

const DEPARTMENTS = [
  'All',
  'Science and Humanities',
  'Information Technology',
  'Computer Science and Business Systems',
  'Computer Science and Design',
  'Electronics and Communication',
  'Electronics and Electrical',
  'Mechanical',
  'Civil',
  'ECE(ACT)',
  'ECE(VLSI)'
];

const Dashboard = () => {
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedDept, setSelectedDept] = useState('All');
  const [selectedYear, setSelectedYear] = useState('All');
  const [selectedSem, setSelectedSem] = useState('All');
  const [selectedReg, setSelectedReg] = useState('All');
  const [sortBy, setSortBy] = useState('recent'); // 'recent' | 'popular' | 'rated'
  const [feedMode, setFeedMode] = useState('all'); // 'all' | 'following'

  const [currentUser, setCurrentUser] = useState(getStoredUser);
  const [followingIds, setFollowingIds] = useState(new Set());
  const [savedNoteIds, setSavedNoteIds] = useState(new Set());
  const [ratingModalNote, setRatingModalNote] = useState(null);
  const [ratingInput, setRatingInput] = useState(5);
  const [authNotice, setAuthNotice] = useState('');

  const regulationOptions = useMemo(() => getRegulationOptions(), []);

  // Available year options depending on selected department
  const availableYears = useMemo(() => {
    if (selectedDept === 'Science and Humanities') {
      return ['1st Year'];
    }
    if (selectedDept === 'All') {
      return ['All', '1st Year', '2nd Year', '3rd Year', '4th Year'];
    }
    return ['All', '2nd Year', '3rd Year', '4th Year'];
  }, [selectedDept]);

  // Available semester options depending on selected department & year
  const availableSemesters = useMemo(() => {
    return getSemestersForSelection(selectedDept, selectedYear);
  }, [selectedDept, selectedYear]);

  // Handle department changes and synchronize year & semester logic
  const handleDepartmentSelect = (dept) => {
    setSelectedDept(dept);
    if (dept === 'Science and Humanities') {
      setSelectedYear('1st Year');
      if (selectedSem !== 'All' && !YEAR_TO_SEMESTERS['1st Year'].includes(selectedSem)) {
        setSelectedSem('All');
      }
    } else if (dept !== 'All' && selectedYear === '1st Year') {
      setSelectedYear('All');
      if (selectedSem !== 'All' && YEAR_TO_SEMESTERS['1st Year'].includes(selectedSem)) {
        setSelectedSem('All');
      }
    }
  };

  const handleYearSelect = (yearVal) => {
    setSelectedYear(yearVal);
    if (yearVal !== 'All' && selectedSem !== 'All' && SEMESTER_TO_YEAR[selectedSem] !== yearVal) {
      setSelectedSem('All');
    }
  };

  const handleSemesterSelect = (semVal) => {
    setSelectedSem(semVal);
    if (semVal !== 'All') {
      const targetYear = SEMESTER_TO_YEAR[semVal];
      if (targetYear) {
        setSelectedYear(targetYear);
        if (targetYear === '1st Year' && selectedDept !== 'All' && selectedDept !== 'Science and Humanities') {
          setSelectedDept('Science and Humanities');
        } else if (targetYear !== '1st Year' && selectedDept === 'Science and Humanities') {
          setSelectedDept('All');
        }
      }
    }
  };

  // Refresh current user info & initial data
  useEffect(() => {
    const fetchUserData = async () => {
      const token = getAuthToken();
      if (!token) return;
      try {
        const res = await apiFetch('/api/users/me');
        if (res.ok) {
          const user = await res.json();
          setCurrentUser(user);
          setFollowingIds(new Set(user.following || []));
          setSavedNoteIds(new Set(user.saved_notes || []));
        }
      } catch (e) {
        console.error('Error fetching current user', e);
      }
    };
    fetchUserData();
  }, []);

  // Fetch notes when department, year, semester, regulation, sort, or feed mode changes
  useEffect(() => {
    const fetchNotes = async () => {
      setLoading(true);
      try {
        let endpoint = '/api/notes';
        if (feedMode === 'following') {
          endpoint = `/api/notes/feed?sort=${encodeURIComponent(sortBy)}`;
        } else {
          const params = new URLSearchParams();
          if (selectedDept && selectedDept !== 'All') params.append('dept', selectedDept);
          if (selectedYear && selectedYear !== 'All') params.append('year', selectedYear);
          if (selectedSem && selectedSem !== 'All') params.append('sem', selectedSem);
          if (selectedReg && selectedReg !== 'All') params.append('reg', selectedReg);
          if (sortBy) params.append('sort', sortBy);
          if (params.toString()) {
            endpoint += `?${params.toString()}`;
          }
        }

        const response = await apiFetch(endpoint);
        if (response.ok) {
          const data = await response.json();
          setNotes(data);
        }
      } catch (error) {
        console.error('Failed to fetch notes', error);
      } finally {
        setLoading(false);
      }
    };

    fetchNotes();
  }, [selectedDept, selectedYear, selectedSem, selectedReg, sortBy, feedMode]);

  // Client-side search filtering across title, subject, uploader, department, year, semester, regulation
  const filteredNotes = useMemo(() => {
    if (!searchQuery.trim()) return notes;
    const q = searchQuery.toLowerCase();
    return notes.filter(note =>
      (note.title && note.title.toLowerCase().includes(q)) ||
      (note.subject && note.subject.toLowerCase().includes(q)) ||
      (note.uploader_name && note.uploader_name.toLowerCase().includes(q)) ||
      (note.department && note.department.toLowerCase().includes(q)) ||
      (note.year && note.year.toLowerCase().includes(q)) ||
      (note.semester && note.semester.toLowerCase().includes(q)) ||
      (note.regulation && note.regulation.toLowerCase().includes(q))
    );
  }, [notes, searchQuery]);

  // Toggle Favorite
  const handleToggleFavorite = async (noteId) => {
    const token = getAuthToken();
    if (!token) {
      setAuthNotice('Please log in to save notes to your favorites.');
      return;
    }

    try {
      const res = await apiFetch(`/api/notes/${noteId}/favorite`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setSavedNoteIds(prev => {
          const next = new Set(prev);
          if (data.is_favorite) {
            next.add(noteId);
          } else {
            next.delete(noteId);
          }
          return next;
        });
      }
    } catch (e) {
      console.error('Error toggling favorite', e);
    }
  };

  // Toggle Follow
  const handleToggleFollow = async (targetUserId) => {
    const token = getAuthToken();
    if (!token) {
      setAuthNotice('Please log in to follow students.');
      return;
    }

    try {
      const res = await apiFetch(`/api/users/${targetUserId}/follow`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setFollowingIds(prev => {
          const next = new Set(prev);
          if (data.is_following) {
            next.add(targetUserId);
          } else {
            next.delete(targetUserId);
          }
          return next;
        });
      }
    } catch (e) {
      console.error('Error toggling follow', e);
    }
  };

  // Submit Rating
  const handleRatingSubmit = async (e) => {
    e.preventDefault();
    if (!ratingModalNote) return;

    try {
      const res = await apiFetch(`/api/notes/${ratingModalNote._id}/rate`, {
        method: 'POST',
        body: JSON.stringify({ rating: ratingInput })
      });
      if (res.ok) {
        const data = await res.json();
        setNotes(prev => prev.map(n => {
          if (n._id === ratingModalNote._id) {
            return {
              ...n,
              average_rating: data.average_rating,
              rating_count: data.rating_count
            };
          }
          return n;
        }));
        setRatingModalNote(null);
      } else {
        const err = await res.json();
        setAuthNotice(err.message || 'Failed to submit rating.');
      }
    } catch {
      setAuthNotice('Error submitting rating. Please try again.');
    }
  };

  // Optimistic download counter update on download
  const handleDownloadClick = (noteId) => {
    setNotes(prev => prev.map(n => {
      if (n._id === noteId) {
        return { ...n, downloads: (n.downloads || 0) + 1 };
      }
      return n;
    }));
  };

  return (
    <div className="dashboard-page container pt-8 pb-12">
      {/* Header & Search */}
      <div className="dashboard-header">
        <div>
          <h1 className="mb-2">Explore Subject Notes</h1>
          <p className="text-secondary">Discover high-quality study materials organized by department, year, semester, and regulation.</p>
        </div>

        <div className="search-bar-container">
          <div className="search-input-wrapper">
            <Search className="search-icon" size={20} />
            <input
              type="text"
              className="input search-input"
              placeholder="Search subject, title, sem, or reg..."
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
            />
          </div>
          {searchQuery && (
            <button
              className="btn btn-outline"
              onClick={() => setSearchQuery('')}
              style={{ height: '100%' }}
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {/* Permanent Regulation Warning */}
      <RegulationNotice />

      {/* Inline Auth Notice Banner */}
      {authNotice && (
        <div
          role="alert"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '0.75rem',
            flexWrap: 'wrap',
            padding: '0.85rem 1rem',
            marginBottom: '1.25rem',
            borderRadius: 'var(--radius-md)',
            backgroundColor: '#FFFBEB',
            border: '1px solid #F59E0B',
            color: '#92400E',
            fontSize: '0.9rem'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertCircle size={18} style={{ flexShrink: 0 }} />
            <span>{authNotice}</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            {!getAuthToken() && (
              <Link to="/login" className="btn btn-primary" style={{ padding: '0.35rem 0.85rem', fontSize: '0.82rem' }}>
                Log In
              </Link>
            )}
            <button
              type="button"
              onClick={() => setAuthNotice('')}
              aria-label="Dismiss notice"
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#92400E', width: '32px', height: '32px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
            >
              <X size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Feed Toggle (All vs Following) */}
      <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem', flexWrap: 'wrap' }}>
        <button
          className={`btn ${feedMode === 'all' ? 'btn-primary' : 'btn-outline'}`}
          onClick={() => setFeedMode('all')}
          style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
        >
          <BookOpen size={16} /> All Notes
        </button>
        <button
          className={`btn ${feedMode === 'following' ? 'btn-primary' : 'btn-outline'}`}
          onClick={() => {
            if (!getAuthToken()) {
              setAuthNotice('Please log in to view notes from followed students.');
              return;
            }
            setFeedMode('following');
          }}
          style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
        >
          <Sparkles size={16} /> Following Feed
        </button>
      </div>

      <div className="dashboard-content">
        {/* Sidebar Filters */}
        <aside className="filters-sidebar">
          {feedMode === 'all' && (
            <div className="filter-section">
              <h3 className="filter-title">
                <Filter size={18} /> Departments
              </h3>
              <ul className="filter-list">
                {DEPARTMENTS.map((dept, index) => {
                  const isActive = selectedDept === dept;
                  return (
                    <li key={index}>
                      <button
                        className={`filter-btn ${isActive ? 'active' : ''}`}
                        onClick={() => handleDepartmentSelect(dept)}
                      >
                        {dept === 'Science and Humanities' ? (
                          <span style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', gap: '0.4rem' }}>
                            <span>Science and Humanities</span>
                            <span
                              style={{
                                fontSize: '0.72rem',
                                padding: '0.15rem 0.45rem',
                                borderRadius: '9999px',
                                backgroundColor: isActive ? 'rgba(255, 255, 255, 0.9)' : '#EEF2FF',
                                color: '#4338CA',
                                fontWeight: 600,
                                whiteSpace: 'nowrap',
                                border: '1px solid #C7D2FE',
                                display: 'inline-block'
                              }}
                            >
                              (1st&nbsp;Year)
                            </span>
                          </span>
                        ) : (
                          dept
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          <div className="filter-section mt-8">
            <label htmlFor="sort-notes" className="filter-title">Sort By</label>
            <select
              id="sort-notes"
              className="input mb-4"
              value={sortBy}
              onChange={e => setSortBy(e.target.value)}
            >
              <option value="recent">Recently Added</option>
              <option value="popular">Most Popular (Downloads)</option>
              <option value="rated">Highest Rated</option>
            </select>
          </div>
        </aside>

        {/* Main Grid */}
        <section className="notes-grid-container" aria-label="Study Notes">
          {/* Year, Semester & Regulation Dropdown Bar */}
          {feedMode === 'all' && (
            <div className="glass-card mb-6 filter-dropdown-bar">
              <div className="filter-dropdown-row">
                <div className="filter-dropdown-heading">
                  <GraduationCap size={20} color="var(--primary)" />
                  <span>
                    {selectedDept === 'Science and Humanities'
                      ? '1st Year Foundation'
                      : selectedDept === 'All'
                        ? 'Filter Academic Term'
                        : selectedDept}
                  </span>
                </div>

                <div className="filter-dropdown-controls">
                  <div className="filter-dropdown-group">
                    <label htmlFor="filter-year">Year of Study</label>
                    <select
                      id="filter-year"
                      className="input"
                      value={selectedYear}
                      onChange={e => handleYearSelect(e.target.value)}
                    >
                      {availableYears.map(yr => (
                        <option key={yr} value={yr}>
                          {yr === 'All' ? 'All Years' : yr}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="filter-dropdown-group">
                    <label htmlFor="filter-semester">Semester</label>
                    <select
                      id="filter-semester"
                      className="input"
                      value={selectedSem}
                      onChange={e => handleSemesterSelect(e.target.value)}
                    >
                      <option value="All">All Semesters</option>
                      {availableSemesters.map(sem => (
                        <option key={sem} value={sem}>{sem}</option>
                      ))}
                    </select>
                  </div>

                  <div className="filter-dropdown-group">
                    <label htmlFor="filter-regulation">Regulation</label>
                    <select
                      id="filter-regulation"
                      className="input"
                      value={selectedReg}
                      onChange={e => setSelectedReg(e.target.value)}
                    >
                      <option value="All">All Regulations</option>
                      {regulationOptions.map(reg => (
                        <option key={reg} value={reg}>{reg} Reg</option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>
            </div>
          )}

          {loading ? (
            <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-secondary)' }}>
              Loading lecture notes...
            </div>
          ) : filteredNotes.length === 0 ? (
            <div className="empty-state text-center py-12 glass-card">
              <BookOpen size={48} className="text-secondary mx-auto mb-4" />
              <h3 className="mb-2">No notes found</h3>
              <p className="text-secondary mb-4">
                {feedMode === 'following'
                  ? "You haven't followed any peers with notes yet. Explore all notes and follow contributors!"
                  : `No notes available for ${selectedDept !== 'All' ? selectedDept : 'all departments'} ${selectedYear !== 'All' ? `• ${selectedYear}` : ''} ${selectedSem !== 'All' ? `• ${selectedSem}` : ''} ${selectedReg !== 'All' ? `• ${selectedReg} Reg` : ''}.`}
              </p>
              <Link to="/upload" className="btn btn-primary">Share First Note for this Subject</Link>
            </div>
          ) : (
            <div className="notes-grid">
              {filteredNotes.map(note => {
                const isFavorite = savedNoteIds.has(note._id);
                const isAuthor = currentUser && (currentUser.id === note.uploader_id || currentUser._id === note.uploader_id);
                const isFollowingAuthor = followingIds.has(note.uploader_id);

                return (
                  <div className="note-card" key={note._id}>
                    <div className="note-card-header">
                      <div className="note-icon-wrapper">
                        <BookOpen size={24} color="var(--primary)" />
                      </div>
                      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', justifyContent: 'flex-end', maxWidth: '78%', minWidth: 0 }}>
                        {note.regulation && (
                          <span
                            className="badge"
                            style={{
                              backgroundColor: '#FEF3C7',
                              color: '#92400E',
                              fontWeight: 700,
                              border: '1px solid #F59E0B'
                            }}
                          >
                            {note.regulation} Reg
                          </span>
                        )}
                        {note.semester && (
                          <span
                            className="badge"
                            style={{
                              backgroundColor: '#ECFDF5',
                              color: '#065F46',
                              fontWeight: 600,
                              border: '1px solid #A7F3D0'
                            }}
                          >
                            {note.semester}
                          </span>
                        )}
                        {note.year && (
                          <span
                            className="badge"
                            style={{
                              backgroundColor: '#EEF2FF',
                              color: '#4338CA',
                              fontWeight: 600,
                              border: '1px solid #C7D2FE'
                            }}
                          >
                            {note.year}
                          </span>
                        )}
                        <span className="note-badge">{note.department || 'General'}</span>
                      </div>
                    </div>

                    <h3 className="note-title">{note.title || note.filename}</h3>

                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.5rem', flexWrap: 'wrap', gap: '0.5rem' }}>
                      <p className="note-author" style={{ margin: 0, wordBreak: 'break-word' }}>By {note.uploader_name || 'Anonymous'}</p>
                      {!isAuthor && note.uploader_id && (
                        <button
                          onClick={() => handleToggleFollow(note.uploader_id)}
                          className="btn btn-ghost"
                          style={{
                            fontSize: '0.75rem',
                            padding: '0.2rem 0.5rem',
                            height: 'auto',
                            color: isFollowingAuthor ? '#B45309' : 'var(--text-secondary)'
                          }}
                          title={isFollowingAuthor ? 'Unfollow student' : 'Follow student'}
                        >
                          {isFollowingAuthor ? <><UserCheck size={13} /> Following</> : <><UserPlus size={13} /> Follow</>}
                        </button>
                      )}
                    </div>

                    {note.subject && (
                      <p className="text-secondary text-sm" style={{ marginBottom: '0.5rem' }}>
                        Subject: <strong style={{ color: 'var(--text-primary)' }}>{note.subject}</strong>
                      </p>
                    )}

                    <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: '10px', display: 'flex', justifyContent: 'space-between', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <span>Uploaded {new Date(note.upload_date).toLocaleDateString()}</span>
                      {note.expires_at && (
                        <span>Valid till {new Date(note.expires_at).getFullYear()}</span>
                      )}
                    </div>

                    <div className="note-stats">
                      <button
                        onClick={() => {
                          if (!getAuthToken()) {
                            setAuthNotice('Please log in to rate notes.');
                            return;
                          }
                          setRatingModalNote(note);
                          setRatingInput(Math.round(note.average_rating) || 5);
                        }}
                        style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
                        className="stat"
                        title="Click to rate this note"
                      >
                        <Star size={16} className="star-icon" fill={note.average_rating > 0 ? '#F59E0B' : 'none'} />
                        {note.average_rating > 0 ? note.average_rating : 'Rate'} {note.rating_count ? `(${note.rating_count})` : ''}
                      </button>

                      <span className="stat">
                        <Download size={16} /> {note.downloads || 0}
                      </span>
                    </div>

                    <div className="note-card-footer">
                      <a
                        href={`${API_BASE}/api/files/${note.file_id}?action=download`}
                        download
                        onClick={() => handleDownloadClick(note._id)}
                        className="btn btn-primary"
                        style={{ flex: 1, justifyContent: 'center', display: 'flex', alignItems: 'center', gap: '0.4rem', textDecoration: 'none' }}
                        title="Download notes to your device"
                      >
                        <Download size={16} /> Download
                      </a>
                      <a
                        href={`${API_BASE}/api/files/${note.file_id}?action=view`}
                        target="_blank"
                        rel="noreferrer"
                        className="icon-btn"
                        aria-label={`Preview ${note.title || 'note'} in new tab`}
                        title="Preview in new tab (without downloading)"
                        style={{ textDecoration: 'none' }}
                      >
                        <Eye size={18} />
                      </a>
                      <button
                        className="icon-btn"
                        onClick={() => handleToggleFavorite(note._id)}
                        aria-label={isFavorite ? 'Remove from favorites' : 'Save to favorites'}
                        title={isFavorite ? 'Remove from favorites' : 'Save to favorites'}
                        style={{
                          backgroundColor: isFavorite ? '#FEE2E2' : 'transparent',
                          borderColor: isFavorite ? '#F87171' : 'var(--border-color)',
                          color: isFavorite ? '#EF4444' : 'var(--text-secondary)'
                        }}
                      >
                        <Heart size={20} fill={isFavorite ? '#EF4444' : 'none'} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Rating Modal */}
      {ratingModalNote && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 100
        }}>
          <div className="glass-card" style={{ maxWidth: '400px', width: '90%', padding: '2rem', backgroundColor: '#fff', borderRadius: 'var(--radius-lg)' }}>
            <h3 className="mb-2">Rate &ldquo;{ratingModalNote.title}&rdquo;</h3>
            <p className="text-secondary mb-4 text-sm">How helpful were these notes for your studies?</p>
            <form onSubmit={handleRatingSubmit}>
              <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginBottom: '1.5rem' }}>
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    type="button"
                    key={star}
                    onClick={() => setRatingInput(star)}
                    aria-label={`Rate ${star} stars`}
                    style={{ background: 'none', border: 'none', cursor: 'pointer', minWidth: '36px', minHeight: '36px' }}
                  >
                    <Star
                      size={32}
                      fill={star <= ratingInput ? '#F59E0B' : 'none'}
                      color={star <= ratingInput ? '#F59E0B' : '#CBD5E1'}
                    />
                  </button>
                ))}
              </div>
              <div style={{ display: 'flex', gap: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-outline"
                  style={{ flex: 1 }}
                  onClick={() => setRatingModalNote(null)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  style={{ flex: 1 }}
                >
                  Submit
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Dashboard;
