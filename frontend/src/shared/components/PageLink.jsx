import { Link } from 'react-router-dom';
import './PageLink.css';

// A glowing button that takes you to another page.
// align: 'left' or 'right'. flush removes the side margin, for pages that already have padding.
function PageLink({ to, children, align = 'right', flush = false }) {
  return (
    <div className={`page-link-row ${align} ${flush ? 'flush' : ''}`}>
      <Link to={to} className="page-link-btn">
        {children}
      </Link>
    </div>
  );
}

export default PageLink;