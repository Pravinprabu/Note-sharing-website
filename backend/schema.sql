CREATE TABLE IF NOT EXISTS users (
  id CHAR(24) PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  department VARCHAR(120) NOT NULL DEFAULT '',
  password_hash VARBINARY(255) NOT NULL,
  archived_uploads INT NOT NULL DEFAULT 0,
  archived_downloads INT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_follows (
  follower_id CHAR(24) NOT NULL,
  following_id CHAR(24) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (follower_id, following_id),
  INDEX idx_following (following_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS files (
  id CHAR(24) PRIMARY KEY,
  filename VARCHAR(512) NOT NULL,
  content_type VARCHAR(255) NOT NULL DEFAULT 'application/octet-stream',
  length BIGINT NOT NULL,
  chunk_size INT NOT NULL DEFAULT 262144,
  sha256 CHAR(64) NOT NULL,
  upload_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS file_chunks (
  file_id CHAR(24) NOT NULL,
  chunk_index INT NOT NULL,
  data MEDIUMBLOB NOT NULL,
  PRIMARY KEY (file_id, chunk_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notes (
  id CHAR(24) PRIMARY KEY,
  title VARCHAR(500) NOT NULL,
  department VARCHAR(120) NOT NULL DEFAULT '',
  subject VARCHAR(255) NOT NULL DEFAULT '',
  year VARCHAR(50) NOT NULL DEFAULT '',
  semester VARCHAR(20) NOT NULL DEFAULT '',
  regulation VARCHAR(16) NOT NULL DEFAULT '',
  filename VARCHAR(512) NOT NULL,
  original_filename VARCHAR(512) NOT NULL DEFAULT '',
  file_id CHAR(24) NOT NULL,
  uploader_id CHAR(24) NOT NULL,
  uploader_name VARCHAR(255) NOT NULL DEFAULT 'Anonymous',
  upload_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at DATETIME NOT NULL DEFAULT '2099-12-31 23:59:59',
  downloads INT NOT NULL DEFAULT 0,
  average_rating DECIMAL(3,1) NOT NULL DEFAULT 0.0,
  rating_count INT NOT NULL DEFAULT 0,
  INDEX idx_notes_dept_year (department, year),
  INDEX idx_notes_filters (department, year, semester, regulation),
  INDEX idx_notes_expires (expires_at),
  INDEX idx_notes_uploader (uploader_id),
  INDEX idx_notes_file (file_id),
  INDEX idx_notes_upload_date (upload_date),
  INDEX idx_notes_downloads (downloads),
  INDEX idx_notes_rating (average_rating, downloads)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS saved_notes (
  user_id CHAR(24) NOT NULL,
  note_id CHAR(24) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, note_id),
  INDEX idx_saved_note (note_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS note_ratings (
  note_id CHAR(24) NOT NULL,
  user_id CHAR(24) NOT NULL,
  rating TINYINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (note_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS password_resets (
  email VARCHAR(255) PRIMARY KEY,
  otp VARCHAR(16) NOT NULL,
  expires_at DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS feedbacks (
  id CHAR(24) PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  email VARCHAR(255) NOT NULL,
  category VARCHAR(120) NOT NULL,
  message TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
