import './ThoughtStream.css';

const levelColor = {
  error: '#f85149',
  warning: '#d29922',
  info: '#58a6ff',
};

function ThoughtStream({ events }) {
  return (
    <div className="thought-stream">
      <h3 className="stream-title">Thought Stream</h3>
      <div className="stream-list">
        {events.map((event) => (
          <div key={event.id} className="stream-item">
            <span className="stream-time">{event.time}</span>
            <span
              className="stream-dot"
              style={{ backgroundColor: levelColor[event.level] }}
            />
            <span className="stream-message" style={{ color: levelColor[event.level] }}>
              {event.message}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default ThoughtStream;