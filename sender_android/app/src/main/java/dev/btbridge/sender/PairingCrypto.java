package dev.btbridge.sender;

import java.security.SecureRandom;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * Public Wi-Fi mode: AES-256-GCM envelopes keyed from the Mac's pairing code. Must match btbridge/pairing.py.
 * Envelope = 0xE5 | nonce (4-byte random prefix + 8-byte counter) | ciphertext + 16-byte tag.
 */
final class PairingCrypto {
    static final byte ENVELOPE = (byte) 0xE5;
    private static final SecureRandom RNG = new SecureRandom();

    private PairingCrypto() { }

    /** PBKDF2-HMAC-SHA256(code digits, salt, 150 000 rounds, 256 bit). Slow: never call on the UI thread. */
    static byte[] deriveKey(String code, byte[] salt) throws Exception {
        String digits = code.replaceAll("[^0-9]", "");
        PBEKeySpec spec = new PBEKeySpec(digits.toCharArray(), salt, 150000, 256);
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
    }

    static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder();
        for (byte x : b) sb.append(String.format("%02x", x));
        return sb.toString();
    }

    /** One per thread: a Cipher object is not thread-safe. */
    static final class Sealer {
        private final SecretKeySpec key;
        private final Cipher cipher;
        private final byte[] prefix = new byte[4];
        private long counter = 0;

        Sealer(byte[] keyBytes) throws Exception {
            key = new SecretKeySpec(keyBytes, "AES");
            cipher = Cipher.getInstance("AES/GCM/NoPadding");
            RNG.nextBytes(prefix);
        }

        byte[] seal(byte[] inner, int length) throws Exception {
            byte[] nonce = new byte[12];
            System.arraycopy(prefix, 0, nonce, 0, 4);
            long c = counter++;
            for (int i = 0; i < 8; i++) nonce[4 + i] = (byte) (c >>> (56 - 8 * i));
            cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, nonce));
            byte[] ct = cipher.doFinal(inner, 0, length);
            byte[] out = new byte[13 + ct.length];
            out[0] = ENVELOPE;
            System.arraycopy(nonce, 0, out, 1, 12);
            System.arraycopy(ct, 0, out, 13, ct.length);
            return out;
        }
    }

    /** The inner packet, or null if this does not decrypt with the key. */
    static byte[] open(byte[] keyBytes, byte[] data, int length) {
        if (length < 30 || data[0] != ENVELOPE) return null;
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(keyBytes, "AES"),
                    new GCMParameterSpec(128, Arrays.copyOfRange(data, 1, 13)));
            return c.doFinal(data, 13, length - 13);
        } catch (Exception e) {
            return null;
        }
    }
}
