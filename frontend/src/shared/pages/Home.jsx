import { Link } from 'react-router-dom';
import './Home.css';

function Home() {
  return (
    <div className="home-page">
      <header className="home-hero">
        <span className="home-badge">LIVE MARKETS · PAPER TRADING · SELF-HEALING CLOUD</span>
        <h1 className="home-title">Zyphora Trade Market</h1>
        <p className="home-subtitle">
          A real-time stock market platform running on self-healing distributed cloud
          infrastructure.
        </p>
      </header>

      <section className="home-cards">
        <Link to="/dashboard" className="home-card-link markets">
          <div className="home-card-wrap">
            <div className="home-card">
              <div className="home-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M3 17l5-5 4 4 8-8" />
                  <path d="M14 8h6v6" />
                </svg>
              </div>
              <h2 className="home-card-title">Markets</h2>
              <p className="home-card-text">
                Live stock prices, watchlists, portfolio tracking, and price alerts.
              </p>
              <ul className="home-points">
                <li>US and Indian stocks with live trends</li>
                <li>Paper trading with virtual money</li>
                <li>Watchlists and price alerts</li>
              </ul>
              <span className="home-card-cta">Enter Markets →</span>
            </div>
          </div>
        </Link>

        <Link to="/resilience" className="home-card-link resilience">
          <div className="home-card-wrap">
            <div className="home-card">
              <div className="home-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z" />
                  <path d="M8 12h2l1.5-3 2 6 1.5-3H16" />
                </svg>
              </div>
              <h2 className="home-card-title">Resilience Dashboard</h2>
              <p className="home-card-text">
                Watch the cloud infrastructure detect, heal, and recover in real time.
              </p>
              <ul className="home-points">
                <li>Live service monitoring</li>
                <li>Automatic crash detection and healing</li>
                <li>A strategy engine that learns</li>
              </ul>
              <span className="home-card-cta">View System →</span>
            </div>
          </div>
        </Link>
      </section>
    </div>
  );
}

export default Home;