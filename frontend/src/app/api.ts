// Everything that talks to the backend. fetch() is used because the browser's EventSource
// cannot send a POST request or an Authorization header.

export interface Doc { id: string; filename: string; status: string; error: string | null }
export interface Citation { number: number; document_id: string; filename: string; page: number }
export interface Message { id?: number; role: 'user' | 'assistant'; content: string; citations: Citation[]; rating?: number }
export interface Conversation { id: string; title: string | null }

export class Api {
  token = sessionStorage.getItem('token');

  setToken(token: string | null): void {
    this.token = token;
    if (token) sessionStorage.setItem('token', token);
    else sessionStorage.removeItem('token');
  }

  private async send(url: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    if (this.token) headers.set('Authorization', `Bearer ${this.token}`);
    const response = await fetch(url, { ...init, headers });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      const detail = typeof body?.detail === 'string' ? body.detail : `error ${response.status}`;
      throw Object.assign(new Error(detail), { status: response.status });
    }
    return response;
  }

  private json(method: string, body: unknown): RequestInit {
    return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  }

  async auth(path: 'login' | 'register', email: string, password: string): Promise<void> {
    const response = await this.send(`/v1/auth/${path}`, this.json('POST', { email, password }));
    this.setToken((await response.json()).token);
  }

  async documents(): Promise<Doc[]> {
    return (await (await this.send('/v1/documents?limit=50')).json()).items;
  }

  async upload(file: File): Promise<void> {
    const form = new FormData();
    form.append('file', file);
    await this.send('/v1/documents', { method: 'POST', body: form });
  }

  async deleteDocument(id: string): Promise<void> {
    await this.send(`/v1/documents/${id}`, { method: 'DELETE' });
  }

  async conversations(): Promise<Conversation[]> {
    return (await this.send('/v1/conversations')).json();
  }

  async newConversation(): Promise<string> {
    return (await (await this.send('/v1/conversations', { method: 'POST' })).json()).id;
  }

  async messages(id: string): Promise<Message[]> {
    return (await this.send(`/v1/conversations/${id}/messages`)).json();
  }

  async rate(messageId: number, rating: 1 | -1): Promise<void> {
    await this.send(`/v1/messages/${messageId}/feedback`, this.json('PUT', { rating }));
  }

  /** Reads the Server-Sent Events and calls onEvent for each one. */
  async ask(conversation: string, content: string, onEvent: (name: string, data: any) => void): Promise<void> {
    const response = await this.send(`/v1/conversations/${conversation}/messages`, this.json('POST', { content }));
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += value;
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop()!; // the last piece may be incomplete
      for (const block of blocks) {
        const [eventLine, dataLine] = block.split('\n');
        onEvent(eventLine.slice('event: '.length), JSON.parse(dataLine.slice('data: '.length)));
      }
    }
  }
}