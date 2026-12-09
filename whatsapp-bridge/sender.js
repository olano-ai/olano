'use strict';
/**
 * Who sent a message, in every form WhatsApp published.
 *
 * WhatsApp addresses a user either by phone number (`<phone>@s.whatsapp.net`)
 * or by a privacy-preserving Linked IDentifier (`<random>@lid`). Baileys 7
 * puts the form the message was addressed with in the sender field and the
 * other form, when WhatsApp sent it, next to it:
 *
 *   direct chat: key.remoteJid   + key.remoteJidAlt
 *   group:       key.participant + key.participantAlt
 *
 * Either field can hold either form (`key.addressingMode` says which one the
 * primary is). Baileys 6 named the alternates `senderPn` / `senderLid` /
 * `participantPn` / `participantLid` instead; those are still read, so a key
 * of either shape gives the same answer.
 *
 * The Python adapter matches `allowed_users` and `owner_users` against all
 * three fields it gets back, so a user listed by phone number is recognised
 * even when the message arrived LID-addressed. That only works when the phone
 * form actually reaches it, which is what this module is for.
 *
 * Kept free of dependencies and side effects so it can be tested on its own:
 * `index.js` connects to WhatsApp as soon as it is loaded.
 */

function normalizeJid(jid) {
  if (!jid) return '';
  // Baileys jids look like "12345:7@s.whatsapp.net". Strip the device suffix.
  return String(jid).replace(/:\d+@/, '@');
}

function isPhoneJid(jid) {
  return typeof jid === 'string' && /@(s\.whatsapp\.net|c\.us)$/.test(jid);
}

function isLidJid(jid) {
  return typeof jid === 'string' && jid.endsWith('@lid');
}

/**
 * Returns `{ senderId, senderPn, senderLid }`, each normalized ('' when
 * unknown).
 *
 * `senderId` keeps the meaning it had under Baileys 6, because the adapter
 * keys users on it: in a direct chat the phone JID when known, else the chat;
 * in a group the participant as the message addressed it. Only `senderPn` and
 * `senderLid` gain the extra forms.
 */
function senderIdentity(key, isGroup) {
  const k = key || {};
  const chatId = k.remoteJid || '';
  const primary = isGroup ? k.participant : k.remoteJid;
  const candidates = [
    primary,
    isGroup ? k.participantAlt : k.remoteJidAlt,
    // Baileys 6 spellings.
    isGroup ? k.participantPn : k.senderPn,
    isGroup ? k.participantLid : k.senderLid,
    k.senderPn,
    k.senderLid,
  ].filter((j) => typeof j === 'string' && j);

  const senderPn = normalizeJid(candidates.find(isPhoneJid) || '');
  const senderLid = normalizeJid(candidates.find(isLidJid) || '');
  const senderId = isGroup
    ? normalizeJid(primary || '') || normalizeJid(chatId)
    : senderPn || normalizeJid(chatId);
  return { senderId, senderPn, senderLid };
}

/**
 * Same as `senderIdentity`, plus a phone number looked up from the LID when
 * WhatsApp sent only the LID. `lookupPn(lid)` is Baileys 7's
 * `signalRepository.lidMapping.getPNForLID`, which reads the mappings this
 * account has already learned (local cache and key store); it never blocks a
 * message: a failure or a non-phone answer leaves the identity as it was.
 * The `isGroup` argument is passed through to `senderIdentity`.
 */
async function resolveSenderIdentity(key, isGroup, lookupPn) {
  const identity = senderIdentity(key, isGroup);
  if (identity.senderPn || !identity.senderLid || typeof lookupPn !== 'function') {
    return identity;
  }
  try {
    const pn = normalizeJid(await lookupPn(identity.senderLid));
    if (isPhoneJid(pn)) {
      // `senderId` stays as addressed, so a user the adapter already knows by
      // LID keeps the same id; the phone form reaches it through `senderPn`.
      return { ...identity, senderPn: pn };
    }
  } catch {
    /* no mapping known: keep the LID */
  }
  return identity;
}

module.exports = { normalizeJid, isPhoneJid, isLidJid, senderIdentity, resolveSenderIdentity };
