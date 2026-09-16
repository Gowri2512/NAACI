import './ThoughtStream.css';

const levelColor = {
  error: '#ff4d6d',
  warning: '#eab308',
  info: '#00D9FF',
};

function ThoughtStream({ events }) {
  return (
    <div className="thought-stream-wrap">
      <div className="thought-stream">
        <div className="ts-header">
          <h3>THOUGHT STREAM</h3>
        </div>

        <div className="stream-list">
          {events.map((event, i) => (
            <div key={event.id} className="stream-item">
              <span className="stream-time">{event.time}</span>
              <span className="stream-dot-col">
                <span
                  className="stream-dot"
                  style={{ backgroundColor: levelColor[event.level] }}
                />
                {i !== events.length - 1 && <span className="stream-connector" />}
              </span>
              <span className="stream-message" style={{ color: levelColor[event.level] }}>
                {event.message}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default ThoughtStream;