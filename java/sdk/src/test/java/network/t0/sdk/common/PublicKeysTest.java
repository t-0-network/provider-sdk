package network.t0.sdk.common;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Tests for PublicKeys. The shared vectors run in {@code PublicKeyParsingVectorTest}. */
class PublicKeysTest {

    private static final String PUBLIC_KEY_HEX = "044fa1465c087aaf42e5ff707050b8f77d2ce92129c5f300686bdd3adfffe44567713bb7931632837c5268a832512e75599b6964f4484c9531c02e96d90384d9f0";
    private static final String COMPRESSED_PUBLIC_KEY_HEX = "024fa1465c087aaf42e5ff707050b8f77d2ce92129c5f300686bdd3adfffe44567";

    @Test
    void parseHex_validKey_shouldWork() {
        byte[] publicKey = PublicKeys.parseHex(PUBLIC_KEY_HEX);

        assertThat(publicKey).hasSize(65);
        assertThat(publicKey[0]).isEqualTo((byte) 0x04);
    }

    @Test
    void parseHex_with0xPrefix_shouldWork() {
        byte[] publicKey = PublicKeys.parseHex("0x" + PUBLIC_KEY_HEX);

        assertThat(publicKey).hasSize(65);
    }

    @Test
    void parseHex_uppercase_shouldWork() {
        byte[] publicKey = PublicKeys.parseHex(PUBLIC_KEY_HEX.toUpperCase());

        assertThat(publicKey).hasSize(65);
    }

    @Test
    void parseHex_compressedKey_shouldReturnUncompressed() {
        byte[] publicKey = PublicKeys.parseHex("0x" + COMPRESSED_PUBLIC_KEY_HEX);

        assertThat(publicKey).isEqualTo(HexUtils.hexToBytes(PUBLIC_KEY_HEX));
    }

    @Test
    void parseHex_null_shouldThrow() {
        assertThatThrownBy(() -> PublicKeys.parseHex(null))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @ParameterizedTest(name = "rejects \"{0}\"")
    @ValueSource(strings = {"", "0x", "abcd", "0x0400", PUBLIC_KEY_HEX + "zz", " " + PUBLIC_KEY_HEX})
    void parseHex_notAKey_shouldThrow(String publicKeyHex) {
        assertThatThrownBy(() -> PublicKeys.parseHex(publicKeyHex))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void parseHex_offCurve_shouldThrow() {
        assertThatThrownBy(() -> PublicKeys.parseHex("04" + "00".repeat(64)))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
