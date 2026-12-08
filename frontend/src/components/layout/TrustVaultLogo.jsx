/**
 * Custom TRUSTVAULT shield-and-lock brand mark rendered with inline SVG
 * using the Royal Blue (#536DFE) and Purple (#9565F5) / Lavender (#B58AFF) palette.
 */
export function TrustVaultLogo({ size = 22 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <path
        d="M12 2.5L19.5 5.8V11.6C19.5 16.5 16.3 20.6 12 21.8C7.7 20.6 4.5 16.5 4.5 11.6V5.8L12 2.5Z"
        fill="rgba(255, 255, 255, 0.16)"
        stroke="#FFFFFF"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <rect
        x="8.75"
        y="10.75"
        width="6.5"
        height="5.25"
        rx="1.25"
        fill="#FFFFFF"
      />
      <path
        d="M10.2 10.75V9.3C10.2 8.3 11 7.5 12 7.5C13 7.5 13.8 8.3 13.8 9.3V10.75"
        stroke="#FFFFFF"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
