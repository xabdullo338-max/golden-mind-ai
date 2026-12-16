-- PAPER accounts are simulated and must never store exchange credentials.
ALTER TABLE broker_accounts
    ALTER COLUMN api_key_ciphertext DROP NOT NULL,
    ALTER COLUMN api_secret_ciphertext DROP NOT NULL,
    ALTER COLUMN api_key_fingerprint DROP NOT NULL;

ALTER TABLE broker_accounts
    ADD CONSTRAINT broker_account_credentials_by_environment
    CHECK (
      (environment = 'PAPER'
        AND api_key_ciphertext IS NULL
        AND api_secret_ciphertext IS NULL
        AND api_key_fingerprint IS NULL)
      OR
      (environment IN ('TESTNET','LIVE')
        AND api_key_ciphertext IS NOT NULL
        AND api_secret_ciphertext IS NOT NULL
        AND api_key_fingerprint IS NOT NULL)
    );
