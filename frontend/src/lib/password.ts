export const MIN_PASSWORD = 12

export interface PasswordRule {
  label: string
  met: boolean
}

/**
 * The rules an officer can follow while typing. The server decides, and also refuses easily
 * guessed words (backend/app/core/security.py).
 */
export function passwordRules(password: string, personal: string[]): PasswordRule[] {
  const lowered = password.toLowerCase()
  return [
    { label: `At least ${MIN_PASSWORD} characters`, met: [...password].length >= MIN_PASSWORD },
    { label: 'A capital and a small letter', met: /\p{Lu}/u.test(password) && /\p{Ll}/u.test(password) },
    { label: 'A number', met: /\p{Nd}/u.test(password) },
    { label: 'A symbol, such as ! or #', met: /[^\p{L}\p{N}\s]/u.test(password) },
    {
      label: 'Not your name or username',
      met:
        password !== '' &&
        !personal.some((word) => word.length >= 4 && lowered.includes(word.toLowerCase())),
    },
  ]
}
