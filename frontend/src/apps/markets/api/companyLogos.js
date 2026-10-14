// Maps each stock symbol to the company's website domain (used for logos).
const COMPANY_DOMAINS = {
  // US
  AAPL: 'apple.com',
  GOOGL: 'google.com',
  MSFT: 'microsoft.com',
  AMZN: 'amazon.com',
  TSLA: 'tesla.com',
  META: 'meta.com',
  NVDA: 'nvidia.com',
  NFLX: 'netflix.com',
  AMD: 'amd.com',
  INTC: 'intel.com',
  // India (NSE)
  RELIANCE: 'ril.com',
  TCS: 'tcs.com',
  HDFCBANK: 'hdfcbank.com',
  INFY: 'infosys.com',
  ICICIBANK: 'icicibank.com',
  SBIN: 'sbi.co.in',
  BHARTIARTL: 'airtel.in',
  ITC: 'itcportal.com',
  LT: 'larsentoubro.com',
  HINDUNILVR: 'hul.co.in',
};

// Full company names, used when the backend sends an empty name
// or just repeats the ticker (e.g. "NVDA").
const COMPANY_NAMES = {
  // US
  AAPL: 'Apple Inc.',
  GOOGL: 'Alphabet Inc.',
  MSFT: 'Microsoft Corp.',
  AMZN: 'Amazon.com Inc.',
  TSLA: 'Tesla Inc.',
  META: 'Meta Platforms Inc.',
  NVDA: 'NVIDIA Corp.',
  NFLX: 'Netflix Inc.',
  AMD: 'Advanced Micro Devices Inc.',
  INTC: 'Intel Corp.',
  // India (NSE)
  RELIANCE: 'Reliance Industries Ltd.',
  TCS: 'Tata Consultancy Services',
  HDFCBANK: 'HDFC Bank',
  INFY: 'Infosys',
  ICICIBANK: 'ICICI Bank',
  SBIN: 'State Bank of India',
  BHARTIARTL: 'Bharti Airtel',
  ITC: 'ITC',
  LT: 'Larsen & Toubro',
  HINDUNILVR: 'Hindustan Unilever',
};

// Extra words people might type when searching.
const SEARCH_ALIASES = {
  GOOGL: ['google'],
  META: ['facebook', 'instagram', 'whatsapp'],
  AMZN: ['amazon'],
  AMD: ['advanced micro devices'],
  RELIANCE: ['jio', 'ril'],
  TCS: ['tata'],
  HDFCBANK: ['hdfc'],
  ICICIBANK: ['icici'],
  SBIN: ['sbi'],
  BHARTIARTL: ['airtel', 'bharti'],
  LT: ['larsen', 'l&t'],
  HINDUNILVR: ['hul', 'unilever'],
};

export function getLogoUrl(symbol) {
  const domain = COMPANY_DOMAINS[symbol];
  if (!domain) return null;
  return `https://www.google.com/s2/favicons?domain=${domain}&sz=64`;
}

// Use the backend's name if it is a real name, otherwise our fallback.
export function getCompanyName(symbol, apiName) {
  const hasRealName = apiName && apiName.trim() !== '' && apiName !== symbol;
  if (hasRealName) return apiName;
  return COMPANY_NAMES[symbol] || symbol;
}

// True if the search text matches the symbol, the full name, or an alias.
export function matchesSearch(stock, query) {
  const q = query.trim().toLowerCase();
  if (!q) return true;

  const haystack = [
    stock.symbol,
    getCompanyName(stock.symbol, stock.company_name),
    ...(SEARCH_ALIASES[stock.symbol] || []),
  ];

  return haystack.some((text) => text.toLowerCase().includes(q));
}