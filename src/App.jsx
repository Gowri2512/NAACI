import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Login from './apps/markets/pages/Login';
import Register from './apps/markets/pages/register';
import Dashboard from './apps/markets/pages/Dashboard';
import StockDetail from './apps/markets/pages/StockDetail';
import Watchlist from './apps/markets/pages/Watchlist';
import Portfolio from './apps/markets/pages/Portfolio';
import Alerts from './apps/markets/pages/Alerts';
import ResilienceDashboard from './apps/resilience/pages/ResilienceDashboard';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<h1>NAACI Markets - Home</h1>} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/stock/:symbol" element={<StockDetail />} />
        <Route path="/watchlist" element={<Watchlist />} />
        <Route path="/portfolio" element={<Portfolio />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/resilience" element={<ResilienceDashboard />} />
      
      </Routes>
    </BrowserRouter>
  );
}

export default App;