package com.evergreendigital.clinicbridge;

import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.spec.X509EncodedKeySpec;
import java.util.Base64;

public class ReceiptTest {
    public static void main(String[] args) throws Exception {
        byte[] play = Base64.getDecoder().decode(ReceiptVerifier.PUBLIC_KEY);
        KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(play));
        KeyPairGenerator gen = KeyPairGenerator.getInstance("RSA");
        gen.initialize(2048);
        KeyPair sample = gen.generateKeyPair();
        for (String alg : new String[]{"SHA256withRSA", "SHA1withRSA"}) {
            Signature s = Signature.getInstance(alg);
            s.initSign(sample.getPrivate());
            String receipt = "{\"productId\":\"clinicbridge_pro_unlock\"}";
            s.update(receipt.getBytes(StandardCharsets.UTF_8));
            byte[] signature = s.sign();
            byte[] key = sample.getPublic().getEncoded();
            if (!ReceiptVerifier.verify(key, receipt, signature)
                || ReceiptVerifier.verify(key, receipt + " ", signature)
                || ReceiptVerifier.verify(play, receipt, signature)
                || ReceiptVerifier.verify(key, receipt, new byte[0]))
                throw new AssertionError("Unexpected purchase verification result");
        }
        System.out.println("PASS — signed receipt, wrong key, modified and empty signature cases");
    }
}
