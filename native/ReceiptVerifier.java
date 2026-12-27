package com.evergreendigital.clinicbridge;

import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;

// Public app licensing key from Play Console. Never embed service-account credentials.
final class ReceiptVerifier {
    static final String PUBLIC_KEY = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEArWPetFkDKI2tOkV4KXr9XYLxlrO9BHHcrAXec1WgO/pIQvIt/Duwof16Yw0mkEbRLqf4PqYvcHretsH5kleigstkvTdIFj/FZRXlNvz8dkZDn4SZMJupItSxzrm5ZkR/bZ8n0A6pvmGiEJWvzn1uiTeqLvN8EU4kx9eDSySmcpMTzPwa6Sv5uW43ZH582L4dbyieCkShIG7Sgpm53Or5MjeZRozHrCCrw6ggcfmHjcZ1yLdwnHoHbQ9CM/v4BqYrHts/EcYjGEXmsi1/loKWxem1Kk7LWOY3qhroIZ0UA/RZSWRorUkKQ8FYbg8n0MPi0bJeprZhbFZGgEFTWNRwcQIDAQAB";

    static boolean verify(byte[] key, String original, byte[] signature) {
        try {
            PublicKey pub = KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(key));
            // Verify Google's original bytes, including the legacy Play receipt format.
            for (String alg : new String[]{"SHA256withRSA", "SHA1withRSA"}) {
                Signature verifier = Signature.getInstance(alg);
                verifier.initVerify(pub);
                verifier.update(original.getBytes(StandardCharsets.UTF_8));
                if (verifier.verify(signature)) return true;
            }
        } catch (Exception invalid) {
            return false;
        }
        return false;
    }
}
