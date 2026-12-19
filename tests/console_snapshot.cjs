// Optional input for offline browser tests. Never give the browser a relay
// credential or forward an arbitrary browser request to a running service.

async function localSnapshot(source) {
  let url, headers = {};
  if (source === 'sessions') {
    url = new URL('/api/sessions?limit=100', process.env.CCDB_API_URL);
    if (url.hostname !== '127.0.0.1' || url.protocol !== 'http:')
      throw Error('Expected a loopback relay');
  } else if (source === 'board') {
    const token = process.env.CCDB_CONSOLE_TOKEN;
    if (!token) throw Error('Authenticated board requires an existing Console token');
    url = new URL('http://127.0.0.1/console/api/board');
    const port = Number(process.env.CCDB_CONSOLE_PORT);
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error('Invalid Console port');
    url.port = String(port);
    headers = {Authorization:'Bearer '+token};
  } else throw Error('Unknown snapshot source');
  const response = await fetch(url, {headers,redirect:'error',signal:AbortSignal.timeout(15000)});
  if (!response.ok) throw Error('Snapshot failed: HTTP '+response.status);
  // The agent API sends numeric snowflakes. Keep all digits when building
  // the string ids used by the Console.
  const data = JSON.parse(await response.text(), (key,value,context) =>
    key === 'thread_id' && typeof value === 'number' ? context.source : value);
  if (source === 'board') {
    if (!Array.isArray(data.items)) throw Error('Expected a Console board');
    return data;
  }
  const items = data.sessions.map(s => {
    const running = s.state === 'running';
    return {id:'t'+s.thread_id,thread_id:s.thread_id,title:s.thread_name || 'Conversation',
      last_activity_at:s.last_used_at,running,status:running?'running':'idle',bucket:running?'ai':'idle'};
  });
  return {items,slots:{},places:[]};
}

module.exports = {localSnapshot};
