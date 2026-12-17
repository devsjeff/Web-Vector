// Small inline icon set (stroke icons, 20px grid), so the interface does not depend on emoji for its chrome.
// Emoji are kept only where they carry meaning: tone and relationship identity.
import type { SVGProps } from "react";

type P = SVGProps<SVGSVGElement>;

function Svg({ children, ...props }: P) {
  return (
    <svg
      viewBox="0 0 20 20"
      width="1em"
      height="1em"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {children}
    </svg>
  );
}

export const IconSearch = (p: P) => (
  <Svg {...p}><circle cx="9" cy="9" r="5.5" /><path d="m13.5 13.5 3.5 3.5" /></Svg>
);
export const IconBack = (p: P) => (
  <Svg {...p}><path d="M12 4 6 10l6 6" /></Svg>
);
export const IconChat = (p: P) => (
  <Svg {...p}><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h9A1.5 1.5 0 0 1 16 5.5v6a1.5 1.5 0 0 1-1.5 1.5H9l-3.5 3v-3h0A1.5 1.5 0 0 1 4 11.5z" /></Svg>
);
export const IconBrain = (p: P) => (
  <Svg {...p}><path d="M7.5 4.5A2.5 2.5 0 0 0 5 7a2.5 2.5 0 0 0-1 4.5A2.5 2.5 0 0 0 7.5 15.5 2 2 0 0 0 10 14V6a2 2 0 0 0-2.5-1.5zM12.5 4.5A2.5 2.5 0 0 1 15 7a2.5 2.5 0 0 1 1 4.5 2.5 2.5 0 0 1-3.5 4A2 2 0 0 1 10 14" /></Svg>
);
export const IconSliders = (p: P) => (
  <Svg {...p}><path d="M4 6h7M15 6h1M4 14h1M9 14h7" /><circle cx="13" cy="6" r="2" /><circle cx="7" cy="14" r="2" /></Svg>
);
export const IconPin = (p: P) => (
  <Svg {...p}><path d="m11.5 3.5 5 5-2 .8-2.6 2.6.2 3.1-1.1 1.1-3.3-3.3-4.2 4.2M9 9.6 5.7 6.3l1.1-1.1 3.1.2 2.6-2.6z" /></Svg>
);
export const IconTrash = (p: P) => (
  <Svg {...p}><path d="M4.5 6h11M8 6V4.5h4V6M6 6l.6 9.5h6.8L14 6" /></Svg>
);
export const IconSend = (p: P) => (
  <Svg {...p}><path d="M3.5 10 16.5 4l-3.2 12-3.3-4.7zM10 11.3l6.5-7.3" /></Svg>
);
export const IconCheck = (p: P) => (
  <Svg {...p}><path d="m4.5 10.5 3.5 3.5 7.5-8" /></Svg>
);
export const IconPlus = (p: P) => (
  <Svg {...p}><path d="M10 4v12M4 10h12" /></Svg>
);
export const IconClose = (p: P) => (
  <Svg {...p}><path d="m5 5 10 10M15 5 5 15" /></Svg>
);
export const IconLink = (p: P) => (
  <Svg {...p}><path d="M8.5 11.5a3 3 0 0 0 4.2 0l2.6-2.6a3 3 0 0 0-4.2-4.2l-.9.9M11.5 8.5a3 3 0 0 0-4.2 0l-2.6 2.6a3 3 0 0 0 4.2 4.2l.9-.9" /></Svg>
);
export const IconLogout = (p: P) => (
  <Svg {...p}><path d="M8 4.5H5.5A1.5 1.5 0 0 0 4 6v8a1.5 1.5 0 0 0 1.5 1.5H8M12 6.5 15.5 10 12 13.5M15.5 10H8" /></Svg>
);
export const IconSpark = (p: P) => (
  <Svg {...p}><path d="M10 3.5 11.6 8 16 10l-4.4 2L10 16.5 8.4 12 4 10l4.4-2z" /></Svg>
);
export const IconShield = (p: P) => (
  <Svg {...p}><path d="M10 3.5 15.5 5.5V10c0 3-2.3 5.2-5.5 6.5C6.8 15.2 4.5 13 4.5 10V5.5z" /><path d="m7.8 10 1.6 1.6L12.4 8.6" /></Svg>
);
export const IconRefresh = (p: P) => (
  <Svg {...p}><path d="M15.5 8A5.5 5.5 0 0 0 5.2 6M4.5 12a5.5 5.5 0 0 0 10.3 2M15.5 4v4h-4M4.5 16v-4h4" /></Svg>
);
export const IconEdit = (p: P) => (
  <Svg {...p}><path d="m12.5 4.5 3 3L8 15H5v-3z" /></Svg>
);
export const IconWarn = (p: P) => (
  <Svg {...p}><path d="M10 4 17 16H3z" /><path d="M10 8.5v3.2M10 13.8v.1" /></Svg>
);
