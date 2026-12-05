if (Object.prototype.hasOwnProperty.call($json, 'thought')) {
  if (typeof $json.thought !== 'string') {
    throw new Error('Form input must be a string');
  }
  $json.thought = $json.thought.trim();
  if (!$json.thought) {
    throw new Error('Form input is empty');
  }
  if ($json.thought.length > 4000) {
    throw new Error('Form input exceeds 4000 characters');
  }
}

const maskText = (value) => {
  let text = String(value ?? '');

  text = text.replace(
    /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----/gi,
    '[REDACTED_PRIVATE_KEY]',
  );
  text = text.replace(/\bBearer\s+[A-Za-z0-9._~+/=-]{12,}/gi, '[REDACTED_TOKEN]');
  text = text.replace(/\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b/g, '[REDACTED_GITHUB_TOKEN]');
  text = text.replace(/\b(?:AKIA|ASIA)[A-Z0-9]{16}\b/g, '[REDACTED_CLOUD_KEY]');
  text = text.replace(/\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b/g, '[REDACTED_API_TOKEN]');
  text = text.replace(/\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g, '[REDACTED_SLACK_TOKEN]');
  text = text.replace(/\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b/g, '[REDACTED_JWT]');
  text = text.replace(/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi, '[REDACTED_EMAIL]');
  text = text.replace(
    /(?<!\w)(?:\+\d{1,3}[ \t.-]?)?(?:\(?\d{2,4}\)?[ \t.-]?){2,4}\d{2,4}(?!\w)/g,
    (match) => {
      const digits = match.replace(/\D/g, '');
      return digits.length >= 9 && digits.length <= 15 ? '[REDACTED_PHONE]' : match;
    },
  );
  text = text.replace(
    /(?<![\d.])(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])/g,
    '[REDACTED_IPV4]',
  );
  text = text.replace(
    /\b(?:[A-Z0-9_]*)(PASSWORD|PASSWD|SECRET|API[_-]?KEY|ACCESS[_-]?TOKEN|REFRESH[_-]?TOKEN|CLIENT[_-]?SECRET|ENCRYPTION[_-]?KEY)\b["']?(\s*[:=]\s*)["']?([^\s,;"']{4,})/gi,
    (match, key, separator, secret) => secret.startsWith('CHANGE_ME')
      ? match
      : key + separator + '[REDACTED_SECRET]',
  );

  return text;
};

const sanitize = (value) => {
  if (typeof value === 'string') {
    return maskText(value);
  }
  if (Array.isArray(value)) {
    return value.map(sanitize);
  }
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        key,
        /(password|passwd|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|authorization|credential|encryption[_-]?key)/i.test(key)
          ? '[REDACTED_SECRET]'
          : sanitize(item),
      ]),
    );
  }
  return value;
};

$json.audit_payload = sanitize($json);
return $json;
