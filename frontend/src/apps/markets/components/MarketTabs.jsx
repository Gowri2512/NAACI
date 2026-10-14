import './MarketTabs.css';

// To add another market later, add one line here
const MARKETS = [
  { id: 'US', label: 'US Market' },
  { id: 'NSE', label: 'Indian Market' },
];

function MarketTabs({ market, onChange }) {
  return (
    <div className="market-tabs" role="tablist" aria-label="Choose a market">
      {MARKETS.map((item) => (
        <button
          key={item.id}
          type="button"
          role="tab"
          aria-selected={market === item.id}
          className={`market-tab ${market === item.id ? 'active' : ''}`}
          onClick={() => onChange(item.id)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

export default MarketTabs;