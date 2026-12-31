// 档案馆专用线性图标。与页面字体、描边风格一致，不引入第三方图标依赖。
function Svg({ size = 18, strokeWidth = 1.65, children }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
}
export const Archive = p => <Svg {...p}><rect x="3" y="3.5" width="18" height="5" rx="1.4"/><path d="M5 8.5v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-10M9.5 13h5"/></Svg>
export const ArrowDownToLine = p => <Svg {...p}><path d="M12 3v12m0 0 5-5m-5 5-5-5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></Svg>
export const Check = p => <Svg {...p}><path d="m4.5 12.5 5 5 10-11"/></Svg>
export const ChevronLeft = p => <Svg {...p}><path d="m14.5 5-7 7 7 7"/></Svg>
export const ChevronRight = p => <Svg {...p}><path d="m9.5 5 7 7-7 7"/></Svg>
export const Download = p => <Svg {...p}><path d="M12 3v12m0 0 4.5-4.5M12 15l-4.5-4.5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></Svg>
export const File = p => <Svg {...p}><path d="M14 3H6.5A2.5 2.5 0 0 0 4 5.5v13A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V9z"/><path d="M14 3v6h6"/></Svg>
export const FileImage = p => <Svg {...p}><path d="M14 3H6.5A2.5 2.5 0 0 0 4 5.5v13A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V9z"/><path d="M14 3v6h6"/><circle cx="9" cy="13" r="1.3"/><path d="m5 19 5-4.5 3 2 2-2 5 4"/></Svg>
export const FileSpreadsheet = p => <Svg {...p}><path d="M14 3H6.5A2.5 2.5 0 0 0 4 5.5v13A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V9z"/><path d="M14 3v6h6M8 12h8v6H8zM8 15h8M12 12v6"/></Svg>
export const FileText = p => <Svg {...p}><path d="M14 3H6.5A2.5 2.5 0 0 0 4 5.5v13A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V9z"/><path d="M14 3v6h6M8 12h5M8 15.5h8M8 18h5"/></Svg>
export const FolderLock = p => <Svg {...p}><path d="M3 7a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><rect x="8.5" y="12" width="7" height="6" rx="1.2"/><path d="M10 12v-1.3a2 2 0 0 1 4 0V12"/></Svg>
export const LockKeyhole = p => <Svg {...p}><rect x="4" y="10" width="16" height="11" rx="3"/><path d="M7 10V7a5 5 0 0 1 10 0v3"/><circle cx="12" cy="15.3" r="1"/><path d="M12 16v1.6"/></Svg>
export const Minus = p => <Svg {...p}><path d="M5 12h14"/></Svg>
export const Plus = p => <Svg {...p}><path d="M12 5v14M5 12h14"/></Svg>
export const RefreshCw = p => <Svg {...p}><path d="M20 7v5h-5M4 17v-5h5M6.1 8.2a7 7 0 0 1 11.5-1.3L20 12M4 12l2.4 5.1a7 7 0 0 0 11.5-1.3"/></Svg>
export const Search = p => <Svg {...p}><circle cx="10.7" cy="10.7" r="6.7"/><path d="m15.6 15.6 4.4 4.4"/></Svg>
export const ShieldCheck = p => <Svg {...p}><path d="M12 3 4.5 6v5.3c0 4.6 3.2 8 7.5 9.7 4.3-1.7 7.5-5.1 7.5-9.7V6z"/><path d="m8.5 12 2.4 2.4 4.6-5"/></Svg>
export const Sparkles = p => <Svg {...p}><path d="m10 3 1.9 5.3L17 10l-5.1 1.7L10 17l-1.9-5.3L3 10l5.1-1.7z"/><path d="m18.5 14 .8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8zM19 3v3M17.5 4.5h3"/></Svg>
export const Trash2 = p => <Svg {...p}><path d="M4 7h16M9 7V4h6v3M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M10 11v6M14 11v6"/></Svg>
export const Upload = p => <Svg {...p}><path d="M12 16V4m0 0L7 9m5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></Svg>
export const X = p => <Svg {...p}><path d="m6 6 12 12M18 6 6 18"/></Svg>
