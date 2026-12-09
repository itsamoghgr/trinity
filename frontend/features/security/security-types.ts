/** An authenticator app being set up: show the QR code, then ask for a code to confirm. */
export type AuthenticatorSetup = {
  factorId: string
  /** An SVG image of the QR code, ready to use as an image source. */
  qrCodeImage: string
  /** The same secret as text, for people who cannot scan the code. */
  secret: string
}

export type TwoFactorStatus = {
  isEnabled: boolean
  /** The verified authenticator app, when two-factor authentication is on. */
  factorId: string | null
}
