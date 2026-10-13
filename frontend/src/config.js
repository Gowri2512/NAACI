// The ONE place the backend address is written.
// To change it without editing code, create a file named frontend/.env.production
// containing one line:  VITE_API_URL=https://the-new-gateway-address
const DEFAULT_API_URL =
  'https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io';

// Remove any trailing slash so addresses like `${API_BASE_URL}/auth/login` stay clean
export const API_BASE_URL = (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');