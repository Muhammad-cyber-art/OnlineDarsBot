import React from 'react';

// One stroke system for the entire application. Icons inherit the text color.
const paths={
 book:'M4 4h6a3 3 0 0 1 3 3v14a4 4 0 0 0-4-3H4z M20 4h-4a3 3 0 0 0-3 3v14a4 4 0 0 1 4-3h3z',
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M16 3a4 4 0 0 1 0 8 M22 21v-2a4 4 0 0 0-3-3.87 M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 10v2a7 7 0 0 0 14 0v-2 M12 19v3 M8 22h8',
 micOff:'m2 2 20 20 M9 9v3a3 3 0 0 0 5 2 M9 5a3 3 0 0 1 6 0v7 M5 10v2a7 7 0 0 0 12 5 M19 10v2 M12 19v3 M8 22h8',
 monitor:'M3 3h18v14H3z M12 17v4 M8 21h8',
 camera:'M3 7h12v12H3z M15 11l6-4v12l-6-4z',
 chat:'M21 11a9 9 0 0 1-9 9H4l-3 2 2-6A9 9 0 1 1 21 11',
 queue:'M9 5h12 M9 12h12 M9 19h12 M3 4h1v3 M3 11h2l-2 3h2 M3 18h2v3H3',
 hand:'M8 12V5a2 2 0 0 1 4 0v6 M12 9V3a2 2 0 0 1 4 0v8 M16 9V5a2 2 0 0 1 4 0v10a7 7 0 0 1-7 7h-1c-3 0-4-2-6-4l-3-4a2 2 0 0 1 3-3l2 2 M20 9a2 2 0 0 1 3 2v4',
 exit:'M10 17v4H3V3h7v4 M8 12h14 m-5-5 5 5-5 5',
 search:'M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
 x:'m6 6 12 12 M18 6 6 18',
 arrow:'M5 12h14 m-6-6 6 6-6 6',
 back:'M19 12H5 m6-6-6 6 6 6',
 chevron:'m9 5 7 7-7 7',
 down:'m6 9 6 6 6-6',
 plus:'M12 5v14 M5 12h14',
 check:'m5 12 4 4L19 6',
 shield:'m12 2 9 4v6c0 6-9 10-9 10S3 18 3 12V6z m-4 10 3 3 5-5',
 folder:'M3 7V4h6l2 3h10v14H3z',
 settings:'M9 3h6l1 4 4 1v7l-4 1-1 5H9l-1-5-4-1V8l4-1z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 wifi:'M2 8a16 16 0 0 1 20 0 M5 12a11 11 0 0 1 14 0 M8 16a6 6 0 0 1 8 0 M12 20h.01',
 wifiOff:'m2 2 20 20 M2 8a16 16 0 0 1 5-3 M11 4a16 16 0 0 1 11 4 M5 12a11 11 0 0 1 5-2 M16 10a11 11 0 0 1 3 2 M8 16a6 6 0 0 1 8 0 M12 20h.01',
 clock:'M12 8v5l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 info:'M12 11v6 M12 7h.01 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 refresh:'M21 4v6h-6 M3 20v-6h6 M5 7a8 8 0 0 1 14-2l2 5 M3 14l2 5a8 8 0 0 0 14-2',
 send:'m22 2-7 20-4-9-9-4z M22 2 11 13',
 record:'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M14 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
 stop:'M6 6h12v12H6z',
 volume:'M11 4 6 8H2v8h4l5 4z M15 8a6 6 0 0 1 0 8 M18 4a11 11 0 0 1 0 16',
 headphones:'M3 14v-3a9 9 0 0 1 18 0v3 M3 12h4v9H3z M17 12h4v9h-4z',
 menu:'M4 6h16 M4 12h16 M4 18h16',
 link:'m9 15 6-6 M7 14l-2 2a3 3 0 0 0 4 4l4-4a3 3 0 0 0 0-4 M11 8l4-4a3 3 0 0 1 5 5l-2 2',
 download:'M12 3v12 m-5-5 5 5 5-5 M4 16v5h16v-5',
 bell:'M5 17h14l-2-4V9a5 5 0 0 0-10 0v4z M10 21h4',
 loader:'M22 12a10 10 0 1 1-6-9',
 more:'M5 12h.01 M12 12h.01 M19 12h.01',
 sparkle:'m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z',
 maximize:'M15 3h6v6 M9 21H3v-6 M21 3l-7 7 M3 21l7-7',
 minimize:'M4 14h6v6 M20 10h-6V4 M14 10l7-7 M3 21l7-7'
};
export default function Icon({name,size=20,className='',...props}){
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={'icon '+className} {...props}><path d={paths[name]||paths.info}/></svg>;
}
