import { Component, DestroyRef, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Conversation, Doc, Message } from './api';

@Component({
  selector: 'app-root',
  imports: [FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  private api = new Api();

  loggedIn = signal(!!this.api.token);
  error = signal('');
  busy = signal(false);
  documents = signal<Doc[]>([]);
  conversations = signal<Conversation[]>([]);
  messages = signal<Message[]>([]);
  current: string | null = null;
  email = '';
  password = '';
  question = '';

  constructor() {
    // Refresh the list while a document is still being processed
    const timer = setInterval(() => {
      if (this.documents().some((d) => d.status === 'UPLOADED' || d.status === 'PROCESSING')) {
        this.run(() => this.loadDocuments());
      }
    }, 2000);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
    if (this.loggedIn()) this.run(() => this.loadAll());
  }

  /** Every action goes through here, so errors are shown in one place. */
  async run(action: () => Promise<void>): Promise<void> {
    this.error.set('');
    try {
      await action();
    } catch (e: any) {
      if (e.status === 401 && this.loggedIn()) this.logout();
      this.error.set(e.message);
    }
  }

  auth(path: 'login' | 'register') {
    return this.run(async () => {
      await this.api.auth(path, this.email, this.password);
      this.password = '';
      this.loggedIn.set(true);
      await this.loadAll();
    });
  }

  logout(): void {
    this.api.setToken(null);
    this.loggedIn.set(false);
    this.documents.set([]);
    this.messages.set([]);
    this.conversations.set([]);
    this.current = null;
  }

  private async loadAll() {
    await this.loadDocuments();
    this.conversations.set(await this.api.conversations());
  }

  private async loadDocuments() {
    this.documents.set(await this.api.documents());
  }

  upload(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    this.run(async () => {
      await this.api.upload(file);
      await this.loadDocuments();
    }).then(() => (input.value = ''));
  }

  remove(doc: Doc) {
    this.run(async () => {
      await this.api.deleteDocument(doc.id);
      await this.loadDocuments();
    });
  }

  open(id: string | null) {
    this.current = id;
    this.messages.set([]);
    if (id) this.run(async () => this.messages.set(await this.api.messages(id)));
  }

  ask() {
    const content = this.question.trim();
    if (!content || this.busy()) return;
    this.question = '';
    this.busy.set(true);
    this.run(async () => {
      this.current ??= await this.api.newConversation();
      const answer: Message = { role: 'assistant', content: '', citations: [] };
      this.messages.update((list) => [...list, { role: 'user', content, citations: [] }, answer]);
      // Signals compare by reference: replace the object to redraw it
      const patch = (change: Partial<Message>) => {
        Object.assign(answer, change);
        this.messages.update((list) => [...list.slice(0, -1), { ...answer }]);
      };
      await this.api.ask(this.current, content, (name, data) => {
        if (name === 'token') patch({ content: answer.content + data.text });
        if (name === 'citations') patch({ citations: data.items });
        if (name === 'done') patch({ id: data.message_id });
      });
      this.conversations.set(await this.api.conversations());
    }).then(() => this.busy.set(false));
  }

  rate(message: Message, rating: 1 | -1) {
    this.run(async () => {
      await this.api.rate(message.id!, rating);
      this.messages.update((list) => list.map((m) => (m.id === message.id ? { ...m, rating } : m)));
    });
  }
}