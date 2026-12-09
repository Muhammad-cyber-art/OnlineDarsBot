import React from 'react';
import Icon from '../ui/Icon';

export default function ScreenShareButton({enabled,allowed,busy,reason,onShare}){
 return <button className={'screen-share-button'+(enabled?' secondary':'')} disabled={busy||!allowed} title={reason||''} aria-pressed={enabled} onClick={onShare}><Icon name="monitor" size={18}/>{enabled?'Ekranni to‘xtatish':'Ekran ulashish'}</button>;
}
