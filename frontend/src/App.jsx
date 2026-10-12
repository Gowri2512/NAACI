import { BrowserRouter, Routes, Route } from 'react-router-dom';
import HudBackground from './shared/components/HudBackground';
import AlertWatcher from './shared/components/AlertWatcher';
import Home from './shared/pages/Home';
import Login from './apps/markets/pages/Login';
import Register from './apps/markets/pages/register';
import Dashboard from './apps/markets/pages/Dashboard';
import StockDetail from './apps/markets/pages/StockDetail';
import Watchlist from './apps/markets/pages/Watchlist';
import Portfolio from './apps/markets/pages/Portfolio';
import Alerts from './apps/markets/pages/Alerts';
import ResilienceDashboard from './apps/resilience/pages/ResilienceDashboard';
import ProtectedRoute from './shared/components/ProtectedRoute';

function App() {
  return (
    <BrowserRouter>
      <HudBackground />
      <AlertWatcher />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
        <Route path="/stock/:symbol" element={<ProtectedRoute><StockDetail /></ProtectedRoute>} />
        <Route path="/watchlist" element={<ProtectedRoute><Watchlist /></ProtectedRoute>} />
        <Route path="/portfolio" element={<ProtectedRoute><Portfolio /></ProtectedRoute>} />
        <Route path="/alerts" element={<ProtectedRoute><Alerts /></ProtectedRoute>} />
        <Route path="/resilience" element={<ResilienceDashboard />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;