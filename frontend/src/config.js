// The ONE place the backend address is written.
// Override with VITE_API_URL when the frontend should use a different gateway.
const DEFAULT_API_URL =
  'https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io';

// Remove any trailing slash so addresses like `${API_BASE_URL}/auth/login` stay clean
export const API_BASE_URL = (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');