const response = $json;
if (response.done_reason !== 'stop' || !response.message || typeof response.message.content !== 'string') {
  throw new Error('Incomplete Dispatcher response: done_reason=' + response.done_reason);
}

let result;
try {
  result = JSON.parse(response.message.content);
} catch (error) {
  throw new Error('Invalid Dispatcher JSON: ' + error.message);
}

const invalid = (message) => { throw new Error('Invalid Dispatcher output: ' + message); };
const allowedTypes = ['idea', 'improvement', 'bug', 'question', 'other'];
const allowedKeys = ['type', 'summary', 'needs_clarification'];
if (Object.keys(result).some(key => !allowedKeys.includes(key))) invalid('unexpected field');

if (!result || !allowedTypes.includes(result.type)) invalid('unknown type');
if (typeof result.summary !== 'string' || !result.summary.trim()) invalid('summary is empty');
if (result.summary.length > 500) invalid('summary exceeds 500 characters');
if (typeof result.needs_clarification !== 'boolean') invalid('needs_clarification must be boolean');

response.dispatcher = result;
return response;