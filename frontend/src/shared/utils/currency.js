// Formats a price in the right currency.
// US stocks use dollars ($1,234.50). Indian stocks use rupees (₹1,234.50),
// with Indian digit grouping (₹1,23,456.00).
const formatters = {};

const getFormatter = (currency) => {
  const code = currency === 'INR' ? 'INR' : 'USD';
  if (!formatters[code]) {
    formatters[code] = new Intl.NumberFormat(code === 'INR' ? 'en-IN' : 'en-US', {
      style: 'currency',
      currency: code,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }
  return formatters[code];
};

export const formatMoney = (amount, currency = 'USD') =>
  getFormatter(currency).format(Number(amount));

export const currencySymbol = (currency = 'USD') => (currency === 'INR' ? '₹' : '$');

// A quote without a currency is treated as a US (dollar) quote
export const currencyOf = (stock) => (stock && stock.currency === 'INR' ? 'INR' : 'USD');

export const isNse = (stock) => Boolean(stock) && stock.market === 'NSE';