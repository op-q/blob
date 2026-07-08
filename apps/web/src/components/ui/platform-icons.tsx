type IconProps = { className?: string };

export function AppleIcon({ className }: IconProps) {
  return (
    <svg className={className} fill="currentColor" height="22" viewBox="0 0 24 24" width="22" aria-hidden="true">
      <path d="M16.36 12.78c-.02-2.14 1.75-3.17 1.83-3.22-1-1.46-2.55-1.66-3.1-1.68-1.32-.13-2.58.78-3.25.78-.67 0-1.7-.76-2.8-.74-1.44.02-2.77.84-3.51 2.13-1.5 2.6-.38 6.44 1.07 8.55.71 1.03 1.55 2.19 2.66 2.15 1.07-.04 1.47-.69 2.76-.69 1.29 0 1.65.69 2.78.67 1.15-.02 1.87-1.05 2.57-2.09.81-1.2 1.14-2.36 1.16-2.42-.03-.01-2.22-.85-2.24-3.4zM14.3 6.25c.59-.72.99-1.71.88-2.71-.85.03-1.88.57-2.49 1.28-.55.63-1.03 1.64-.9 2.61.95.07 1.92-.48 2.51-1.18z" />
    </svg>
  );
}

export function AndroidIcon({ className }: IconProps) {
  return (
    <svg className={className} fill="currentColor" height="22" viewBox="0 0 24 24" width="22" aria-hidden="true">
      <path d="M6 9v7.5A1.5 1.5 0 0 0 7.5 18h.5v2.75a1.25 1.25 0 0 0 2.5 0V18h3v2.75a1.25 1.25 0 0 0 2.5 0V18h.5a1.5 1.5 0 0 0 1.5-1.5V9H6zM4.25 9A1.25 1.25 0 0 0 3 10.25v4.5a1.25 1.25 0 0 0 2.5 0v-4.5A1.25 1.25 0 0 0 4.25 9zm15.5 0a1.25 1.25 0 0 0-1.25 1.25v4.5a1.25 1.25 0 0 0 2.5 0v-4.5A1.25 1.25 0 0 0 19.75 9zM15.6 3.2l1.02-1.5a.3.3 0 0 0-.5-.34l-1.06 1.55A6.5 6.5 0 0 0 12 2.3c-1.1 0-2.14.24-3.06.66L7.88 1.4a.3.3 0 1 0-.5.33L8.4 3.2A5.4 5.4 0 0 0 6 8h12a5.4 5.4 0 0 0-2.4-4.8zM9.5 6.1a.75.75 0 1 1 0-1.5.75.75 0 0 1 0 1.5zm5 0a.75.75 0 1 1 0-1.5.75.75 0 0 1 0 1.5z" />
    </svg>
  );
}

export function LinuxIcon({ className }: IconProps) {
  return (
    <svg className={className} fill="currentColor" height="22" viewBox="0 0 24 24" width="22" aria-hidden="true">
      <path d="M12 2c-2 0-3.3 1.6-3.3 3.8 0 1.3.2 2.1.2 3 0 .9-.6 1.6-1.4 2.9-.9 1.4-2 2.9-2 4.9 0 .6.2 1.1.6 1.4-.1.4-.1.8.1 1.1.3.5.9.7 1.7.8.7.1 1.4.4 2 .8.5.4 1.2.6 1.8.6h.6c.6 0 1.3-.2 1.8-.6.6-.4 1.3-.7 2-.8.8-.1 1.4-.3 1.7-.8.2-.3.2-.7.1-1.1.4-.3.6-.8.6-1.4 0-2-1.1-3.5-2-4.9-.8-1.3-1.4-2-1.4-2.9 0-.9.2-1.7.2-3C15.3 3.6 14 2 12 2zm-1.6 4.1c.4 0 .7.4.7.9s-.3.9-.7.9-.7-.4-.7-.9.3-.9.7-.9zm3.2 0c.4 0 .7.4.7.9s-.3.9-.7.9-.7-.4-.7-.9.3-.9.7-.9zM12 8.6c.9 0 1.8.5 1.8 1 0 .3-.4.5-.9.7-.3.2-.6.4-.9.4s-.6-.2-.9-.4c-.5-.2-.9-.4-.9-.7 0-.5.9-1 1.8-1z" />
    </svg>
  );
}

export function TerminalIcon({ className }: IconProps) {
  return (
    <svg className={className} fill="none" height="22" viewBox="0 0 24 24" width="22" aria-hidden="true">
      <rect height="16" rx="2.5" stroke="currentColor" strokeWidth="1.8" width="20" x="2" y="4" />
      <path d="M6.5 9l3 3-3 3M12.5 15h4" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" />
    </svg>
  );
}

export function WindowsIcon({ className }: IconProps) {
  return (
    <svg className={className} fill="currentColor" height="22" viewBox="0 0 24 24" width="22" aria-hidden="true">
      <path d="M3 5.4l7.2-.98v6.94H3V5.4zm0 13.2l7.2.98v-6.86H3v5.88zM11.1 4.3L21 3v8.36h-9.9V4.3zm0 15.4L21 21v-8.28h-9.9v6.98z" />
    </svg>
  );
}
