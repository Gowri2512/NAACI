import { Link, useNavigate } from 'react-router-dom';
import './Navbar.css';

function Navbar() {
  const navigate = useNavigate();

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user_name');
    localStorage.removeItem('user_email');
    navigate('/login');
  };

  return (
    <div className="navbar-wrap">
      <nav className="navbar">
        <div className="navbar-brand">
          <svg className="navbar-logo-mark" viewBox="0 0 40 40" fill="none">
            <path d="M20 4 L34 32 L24 32 L20 22 L16 32 L6 32 Z" fill="url(#navLogoGrad)" />
            <defs>
              <linearGradient id="navLogoGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#00D9FF" />
                <stop offset="100%" stopColor="#B026FF" />
              </linearGradient>
            </defs>
          </svg>
          <span className="navbar-brand-text">Zyphora Trade Market</span>
        </div>

        <div className="navbar-links">
          <Link to="/dashboard">Dashboard</Link>
          <Link to="/watchlist">Watchlist</Link>
          <Link to="/portfolio">Portfolio</Link>
          <Link to="/alerts">Alerts</Link>
          <button className="logout-btn" onClick={handleLogout}>Logout</button>
        </div>
      </nav>
    </div>
  );
}

export default Navbar;