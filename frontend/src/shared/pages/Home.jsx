import { Link } from 'react-router-dom';
import './Home.css';

function Home() {
  return (
    <div className="home-page">
      <div className="home-hero">
        <h1>NAACI</h1>
        <p className="home-tagline">
          A real-time stock market platform running on self-healing distributed cloud infrastructure.
        </p>
      </div>

      <div className="home-cards">
        <Link to="/dashboard" className="home-card">
          <h2>Markets</h2>
          <p>Live stock prices, watchlists, portfolio tracking, and price alerts.</p>
          <span className="home-card-cta">Enter Markets →</span>
        </Link>

        <Link to="/resilience" className="home-card">
          <h2>Resilience Dashboard</h2>
          <p>Watch the cloud infrastructure detect, heal, and recover in real time.</p>
          <span className="home-card-cta">View System →</span>
        </Link>
      </div>
    </div>
  );
}

export default Home;