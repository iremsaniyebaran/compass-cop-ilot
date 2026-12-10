// Passkey-signed approvals (docs/security.md S2.1). When the server answers "signature_required", the browser's own
// passkey window opens: first, once per person and device, to create a passkey; then to sign exactly this action.
// The private key stays on the device; the server and later an auditor check the signature (core/passkeys.py).
// No screen of our own: the operating system shows the fingerprint / face / PIN prompt.

type Json = Record<string, unknown>

const toBuf = (s: string): ArrayBuffer => {
  const b64 = s.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(s.length / 4) * 4, '=')
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out.buffer
}

const toB64 = (buf: ArrayBuffer | null): string | null => {
  if (!buf) return null
  let bin = ''
  for (const b of new Uint8Array(buf)) bin += String.fromCharCode(b)
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

const ids = (list: unknown) =>
  Array.isArray(list) ? list.map((c: Json) => ({ ...c, id: toBuf(String(c.id)) })) : undefined

function creationOptions(o: Json): PublicKeyCredentialCreationOptions {
  const user = o.user as Json
  return {
    ...(o as object),
    challenge: toBuf(String(o.challenge)),
    user: { ...(user as object), id: toBuf(String(user.id)) },
    excludeCredentials: ids(o.excludeCredentials),
  } as PublicKeyCredentialCreationOptions
}

function requestOptions(o: Json): PublicKeyCredentialRequestOptions {
  return {
    ...(o as object),
    challenge: toBuf(String(o.challenge)),
    allowCredentials: ids(o.allowCredentials),
  } as PublicKeyCredentialRequestOptions
}

function asJson(cred: PublicKeyCredential): Json {
  const r = cred.response as AuthenticatorAttestationResponse & AuthenticatorAssertionResponse
  const response: Json = { clientDataJSON: toB64(r.clientDataJSON) }
  if ('attestationObject' in r && r.attestationObject) response.attestationObject = toB64(r.attestationObject)
  if ('authenticatorData' in r && r.authenticatorData) {
    response.authenticatorData = toB64(r.authenticatorData)
    response.signature = toB64(r.signature)
    response.userHandle = toB64(r.userHandle)
  }
  return { id: cred.id, rawId: toB64(cred.rawId), type: cred.type, response, clientExtensionResults: {} }
}

export const PASSKEY_UNAVAILABLE =
  "The passkey step was cancelled, or this device can't use passkeys. Nothing was approved."

/** Create a passkey on this device (registration options from the server). */
export async function createPasskey(options: Json): Promise<Json> {
  if (!window.PublicKeyCredential || !navigator.credentials) throw new Error(PASSKEY_UNAVAILABLE)
  const cred = await navigator.credentials.create({ publicKey: creationOptions(options) }).catch(() => null)
  if (!cred) throw new Error(PASSKEY_UNAVAILABLE)
  return asJson(cred as PublicKeyCredential)
}

/** Sign one action with this device's passkey (request options carry the action's challenge). */
export async function signWithPasskey(options: Json): Promise<Json> {
  if (!window.PublicKeyCredential || !navigator.credentials) throw new Error(PASSKEY_UNAVAILABLE)
  const cred = await navigator.credentials.get({ publicKey: requestOptions(options) }).catch(() => null)
  if (!cred) throw new Error(PASSKEY_UNAVAILABLE)
  return asJson(cred as PublicKeyCredential)
}
