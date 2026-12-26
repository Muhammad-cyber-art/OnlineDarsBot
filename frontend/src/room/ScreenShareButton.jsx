import React from 'react';
import Icon from '../ui/Icon';

export default function ScreenShareButton({ enabled, allowed, busy, reason, onShare, className = '', size = 24 }) {
  const label = enabled ? 'Ekranni to‘xtatish' : 'Ekran ulashish';
  const title = reason || label;
  return (
    <button
      type="button"
      className={('screen-share-button media-icon-btn' + (enabled ? ' is-active' : '') + (className ? ' ' + className : ''))}
      disabled={busy || !allowed}
      title={title}
      aria-label={reason ? `${label} — ${reason}` : label}
      aria-pressed={enabled}
      onClick={onShare}
    >
      <Icon name={enabled ? 'monitorOff' : 'monitor'} size={size} />
    </button>
  );
}
