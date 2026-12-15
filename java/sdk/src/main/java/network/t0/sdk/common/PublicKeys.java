package network.t0.sdk.common;

import org.bouncycastle.crypto.ec.CustomNamedCurves;
import org.bouncycastle.math.ec.ECCurve;

/**
 * The SDK's one parser of secp256k1 public keys (rule V2): of the configured network key, of the
 * X-Public-Key header and of the key a signature is verified with.
 *
 * <p>Internal to the SDK. It is public only because packages of one library cannot share a class
 * otherwise.
 */
public final class PublicKeys {

    private static final ECCurve CURVE = CustomNamedCurves.getByName("secp256k1").getCurve();

    private PublicKeys() {
        // Utility class
    }

    /**
     * Parses a key given in hex: an optional 0x or 0X prefix, then strict hex (no whitespace, even
     * length) of a key that {@link #parse} takes.
     *
     * @return the key's 65-byte uncompressed encoding, the same for every form of one key
     * @throws IllegalArgumentException if the hex is malformed or the bytes are not a key on the curve
     */
    public static byte[] parseHex(String publicKeyHex) {
        byte[] publicKey;
        try {
            publicKey = HexUtils.hexToBytes(HexUtils.stripHexPrefix(publicKeyHex == null ? "" : publicKeyHex));
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException(Messages.PUBLIC_KEY_NOT_HEX);
        }
        if (publicKey.length == 0) {
            throw new IllegalArgumentException(Messages.PUBLIC_KEY_NOT_HEX);
        }
        return parse(publicKey);
    }

    /**
     * Parses a compressed (33 bytes, 02 or 03) or uncompressed (65 bytes, 04) point on secp256k1.
     * decodePoint also accepts the hybrid forms (06, 07) and the point at infinity (00), so the
     * form is checked first.
     *
     * @return the key's 65-byte uncompressed encoding
     * @throws IllegalArgumentException with "not a point on secp256k1" for any other bytes
     */
    public static byte[] parse(byte[] publicKey) {
        boolean compressed = publicKey.length == 33 && (publicKey[0] == 0x02 || publicKey[0] == 0x03);
        boolean uncompressed = publicKey.length == 65 && publicKey[0] == 0x04;
        if (!compressed && !uncompressed) {
            throw new IllegalArgumentException(Messages.PUBLIC_KEY_NOT_A_POINT);
        }
        try {
            return CURVE.decodePoint(publicKey).getEncoded(false);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException(Messages.PUBLIC_KEY_NOT_A_POINT);
        }
    }
}
