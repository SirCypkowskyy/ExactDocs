// Mirrors the backend's rules (identity/constants/); the server stays the authority.

/** The shortest password an account may have. */
export const MIN_PASSWORD_LENGTH = 12;

/** The longest password the server reads. */
export const MAX_PASSWORD_LENGTH = 1024;

/** The longest username an account may have. */
export const MAX_USERNAME_LENGTH = 64;
