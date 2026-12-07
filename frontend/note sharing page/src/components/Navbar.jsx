import React, { useState, useEffect } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { BookOpen, User, LogOut, Upload, Menu, X } from 'lucide-react';
import { getStoredUser, clearAuthSession } from '../utils/api';
import './Navbar.css';

const Navbar = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const isAuthPage = location.pathname === '/login' || location.pathname === '/signup';

  const [currentUser, setCurrentUser] = useState(getStoredUser);
  const [openMenuPath, setOpenMenuPath] = useState(null);
  const isMobileMenuOpen = openMenuPath === location.pathname;

  useEffect(() => {
    const syncAuth = () => {
      setCurrentUser(getStoredUser());
    };
    window.addEventListener('authChange', syncAuth);
    window.addEventListener('storage', syncAuth);
    return () => {
      window.removeEventListener('authChange', syncAuth);
      window.removeEventListener('storage', syncAuth);
    };
  }, []);

  const toggleMobileMenu = () => {
    setOpenMenuPath((prev) => (prev === location.pathname ? null : location.pathname));
  };

  const closeMobileMenu = () => {
    setOpenMenuPath(null);
  };

  const handleLogout = () => {
    clearAuthSession();
    closeMobileMenu();
    navigate('/login');
  };

  if (isAuthPage) return null;

  return (
    <nav className="navbar" aria-label="Primary Navigation">
      <div className="container nav-container">
        <Link to="/" className="nav-logo" onClick={closeMobileMenu}>
          <BookOpen className="logo-icon" size={24} />
          <span>RMKEC Note Share</span>
        </Link>

        {/* Desktop Navigation Links */}
        <div className="nav-links desktop-only">
          <NavLink
            to="/dashboard"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
          >
            Explore
          </NavLink>
          <NavLink
            to="/leaderboard"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
          >
            Leaderboard
          </NavLink>
          <NavLink
            to="/upload"
            className={({ isActive }) => `btn btn-outline nav-upload-btn ${isActive ? 'active' : ''}`}
          >
            <Upload size={16} /> Upload Notes
          </NavLink>
        </div>

        {/* Desktop Actions */}
        <div className="nav-actions desktop-only">
          {currentUser ? (
            <>
              <NavLink
                to="/profile"
                className={({ isActive }) => `profile-btn ${isActive ? 'active' : ''}`}
                title={`Signed in as ${currentUser.name}`}
                aria-label={`My Profile (${currentUser.name})`}
              >
                <User size={20} />
              </NavLink>
              <button
                type="button"
                onClick={handleLogout}
                className="btn btn-ghost"
                title="Log Out"
                style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#EF4444' }}
              >
                <LogOut size={16} /> Logout
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn btn-ghost">Log in</Link>
              <Link to="/signup" className="btn btn-primary">Sign up</Link>
            </>
          )}
        </div>

        {/* Mobile Hamburger Button */}
        <div className="mobile-toggle">
          {currentUser && (
            <NavLink
              to="/profile"
              className={({ isActive }) => `profile-btn ${isActive ? 'active' : ''}`}
              style={{ marginRight: '0.5rem', width: '2.5rem', height: '2.5rem' }}
              title="Profile"
              aria-label="My Profile"
            >
              <User size={18} />
            </NavLink>
          )}
          <button
            type="button"
            className="icon-btn mobile-menu-btn"
            onClick={toggleMobileMenu}
            aria-label={isMobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={isMobileMenuOpen}
            style={{ width: '2.75rem', height: '2.75rem' }}
          >
            {isMobileMenuOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer Menu */}
      {isMobileMenuOpen && (
        <div className="mobile-menu-drawer">
          <div className="container mobile-menu-content">
            <NavLink
              to="/dashboard"
              className={({ isActive }) => `mobile-nav-link ${isActive ? 'active' : ''}`}
              onClick={closeMobileMenu}
            >
              Explore Notes
            </NavLink>
            <NavLink
              to="/leaderboard"
              className={({ isActive }) => `mobile-nav-link ${isActive ? 'active' : ''}`}
              onClick={closeMobileMenu}
            >
              Leaderboard
            </NavLink>
            <NavLink
              to="/upload"
              className={({ isActive }) => `mobile-nav-link ${isActive ? 'active' : ''}`}
              onClick={closeMobileMenu}
              style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
            >
              <Upload size={18} color="var(--primary)" /> Upload Notes
            </NavLink>

            <div className="mobile-menu-divider" />

            {currentUser ? (
              <div className="mobile-user-section">
                <NavLink
                  to="/profile"
                  className={({ isActive }) => `mobile-nav-link ${isActive ? 'active' : ''}`}
                  onClick={closeMobileMenu}
                  style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
                >
                  <User size={18} /> My Profile ({currentUser.name})
                </NavLink>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="btn btn-outline w-full"
                  style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem', color: '#EF4444', borderColor: '#FEE2E2', marginTop: '0.75rem', minHeight: '44px' }}
                >
                  <LogOut size={16} /> Log Out
                </button>
              </div>
            ) : (
              <div className="mobile-auth-actions" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                <Link to="/login" className="btn btn-outline w-full" style={{ minHeight: '44px' }} onClick={closeMobileMenu}>Log in</Link>
                <Link to="/signup" className="btn btn-primary w-full" style={{ minHeight: '44px' }} onClick={closeMobileMenu}>Sign up</Link>
              </div>
            )}
          </div>
        </div>
      )}
    </nav>
  );
};

export default Navbar;
