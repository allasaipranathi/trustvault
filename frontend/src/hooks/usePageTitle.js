import { useEffect } from 'react';

/**
 * Synchronizes the browser document title with the current TRUSTVAULT route.
 */
export function usePageTitle(title) {
  useEffect(() => {
    const previous = document.title;
    document.title = title
      ? `${title} — TRUSTVAULT`
      : 'TRUSTVAULT — Secure Document Sharing System';
    return () => {
      document.title = previous;
    };
  }, [title]);
}
