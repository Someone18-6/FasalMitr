const P: Record<string, string> = {
  mic: 'M12 14a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0M12 16v4M9 20h6',
  send: 'M5 12h14M13 6l6 6-6 6', x: 'M6 6l12 12M18 6 6 18', stop: 'M7 7h10v10H7z',
  plus: 'M12 5v14M5 12h14', home: 'M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z',
  clock: 'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0', info: 'M12 11v6M12 7.5v.5M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
  trash: 'M5 7h14M10 11v6M14 11v6M6 7l1 12h10l1-12M9 7V4h6v3', retry: 'M4 12a8 8 0 1 1 3 6.2M4 19v-5h5',
  leaf: 'M5 19c0-9 5-14 14-14 0 9-5 14-14 14Zm0 0 8-8', vol: 'M4 10v4h4l5 4V6L8 10zM17 9a4 4 0 0 1 0 6',
}
export default function Icon({ n, className = 'w-6 h-6', fill = false }: { n: string; className?: string; fill?: boolean }) {
  return <svg viewBox="0 0 24 24" className={className} fill={fill ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={P[n]} /></svg>
}
