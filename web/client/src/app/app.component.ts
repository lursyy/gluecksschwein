import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

type Phase = 'waiting' | 'ready' | 'pre_round' | 'round' | 'round_finished';
type RoundMode = 'ramsch' | 'sauspiel' | 'farb_solo' | 'farb_wenz' | 'wenz';
type Suit = 'schelln' | 'herz' | 'blatt' | 'eichel';
type Rank = '7' | '8' | '9' | 'unter' | 'ober' | 'koenig' | '10' | 'ass';

interface Card {
  suit: Suit;
  rank: Rank;
  code: string;
}

interface PlayerSummary {
  playerId: string;
  seat: number;
  displayName: string;
  ready: boolean;
  connected: boolean;
  handCount: number;
}

interface PlayedCard {
  playerId: string;
  card: Card;
}

interface RoomState {
  roomCode: string;
  phase: Phase;
  players: PlayerSummary[];
  currentTurnPlayerId: string | null;
  roundStartingPlayerId: string | null;
  roundMode: RoundMode;
  roundSuit: Suit;
  roundDeciderPlayerId: string | null;
  roundGroups: string[][];
  currentTrick: PlayedCard[];
  completedTrickCount: number;
  scoreBoard: Record<string, number>[];
}

type ServerMessage =
  | { type: 'room_state'; state: RoomState }
  | { type: 'private_hand'; cards: Card[] }
  | { type: 'action_rejected'; code: string; message: string }
  | { type: 'player_joined'; playerId: string }
  | { type: 'player_left'; playerId: string }
  | { type: 'trick_completed'; completed: boolean }
  | { type: 'round_completed'; scoreBoard: Record<string, number>[] };

const ROOM_KEY = 'gluecksschwein.roomCode';
const PLAYER_KEY = 'gluecksschwein.playerId';
const SERVER_KEY = 'gluecksschwein.serverBase';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit, OnDestroy {
  private readonly http = inject(HttpClient);

  readonly suits: Suit[] = ['schelln', 'herz', 'blatt', 'eichel'];
  readonly suitLabels: Record<Suit, string> = {
    schelln: 'Schelln',
    herz: 'Herz',
    blatt: 'Blatt',
    eichel: 'Eichel',
  };
  readonly rankLabels: Record<Rank, string> = {
    '7': '7',
    '8': '8',
    '9': '9',
    unter: 'Unter',
    ober: 'Ober',
    koenig: 'Koenig',
    '10': '10',
    ass: 'Ass',
  };

  serverBase = localStorage.getItem(SERVER_KEY) ?? 'http://localhost:8000';
  displayName = 'Player';
  joinRoomCode = '';
  selectedSuit: Suit = 'schelln';
  status = 'Not connected';

  readonly roomState = signal<RoomState | null>(null);
  readonly hand = signal<Card[]>([]);
  readonly playerId = signal<string | null>(localStorage.getItem(PLAYER_KEY));
  readonly rejected = signal<string | null>(null);

  readonly me = computed(() => {
    const state = this.roomState();
    const id = this.playerId();
    return state?.players.find((player) => player.playerId === id) ?? null;
  });
  readonly isMyTurn = computed(() => this.roomState()?.currentTurnPlayerId === this.playerId());
  readonly canStartRound = computed(() => {
    const state = this.roomState();
    return this.me()?.seat === 0 && (state?.phase === 'ready' || state?.phase === 'round_finished');
  });

  private socket: WebSocket | null = null;

  ngOnInit(): void {
    const roomCode = localStorage.getItem(ROOM_KEY);
    const playerId = localStorage.getItem(PLAYER_KEY);
    if (roomCode && playerId) {
      this.joinRoomCode = roomCode;
      this.connect(roomCode, playerId);
    }
  }

  ngOnDestroy(): void {
    this.socket?.close();
  }

  createRoom(): void {
    this.persistServerBase();
    this.http
      .post<{ roomCode: string; playerId: string }>(`${this.serverBase}/rooms`, {
        displayName: this.displayName,
      })
      .subscribe({
        next: (response) => this.connect(response.roomCode, response.playerId),
        error: () => this.setStatus('Could not create room'),
      });
  }

  joinRoom(): void {
    const roomCode = this.joinRoomCode.trim().toUpperCase();
    if (!roomCode) {
      return;
    }
    this.persistServerBase();
    this.http
      .post<{ playerId: string }>(`${this.serverBase}/rooms/${roomCode}/join`, {
        displayName: this.displayName,
      })
      .subscribe({
        next: (response) => this.connect(roomCode, response.playerId),
        error: () => this.setStatus('Could not join room'),
      });
  }

  reconnect(): void {
    const roomCode = this.joinRoomCode.trim().toUpperCase();
    const playerId = this.playerId();
    if (roomCode && playerId) {
      this.connect(roomCode, playerId);
    }
  }

  leaveLocalRoom(): void {
    this.socket?.close();
    this.socket = null;
    this.roomState.set(null);
    this.hand.set([]);
    this.playerId.set(null);
    localStorage.removeItem(ROOM_KEY);
    localStorage.removeItem(PLAYER_KEY);
    this.setStatus('Not connected');
  }

  setReady(ready: boolean): void {
    this.send({ type: 'set_ready', ready });
  }

  updateName(): void {
    this.send({ type: 'set_player_name', displayName: this.displayName });
  }

  startNextRound(): void {
    this.send({ type: 'start_next_round' });
  }

  chooseRoundMode(roundMode: RoundMode, roundSuit: Suit | null = null): void {
    this.send({ type: 'choose_round_mode', roundMode, roundSuit });
  }

  playCard(card: Card): void {
    this.send({ type: 'play_card', card });
  }

  cardLabel(card: Card): string {
    return `${this.suitLabels[card.suit]} ${this.rankLabels[card.rank]}`;
  }

  playerName(playerId: string | null): string {
    const player = this.roomState()?.players.find((candidate) => candidate.playerId === playerId);
    return player?.displayName ?? 'Unknown';
  }

  scoreFor(row: Record<string, number>, playerId: string): number {
    return row[playerId] ?? 0;
  }

  trackPlayer(_index: number, player: PlayerSummary): string {
    return player.playerId;
  }

  trackCard(_index: number, card: Card): string {
    return card.code;
  }

  private connect(roomCode: string, playerId: string): void {
    this.socket?.close();
    this.joinRoomCode = roomCode;
    this.playerId.set(playerId);
    localStorage.setItem(ROOM_KEY, roomCode);
    localStorage.setItem(PLAYER_KEY, playerId);
    localStorage.setItem(SERVER_KEY, this.serverBase);

    const wsUrl = `${this.websocketBase()}/ws/rooms/${roomCode}?playerId=${encodeURIComponent(playerId)}`;
    this.socket = new WebSocket(wsUrl);
    this.socket.onopen = () => this.setStatus('Connected');
    this.socket.onclose = () => this.setStatus('Disconnected');
    this.socket.onerror = () => this.setStatus('Connection error');
    this.socket.onmessage = (event) => this.handleMessage(JSON.parse(String(event.data)) as ServerMessage);
  }

  private handleMessage(message: ServerMessage): void {
    switch (message.type) {
      case 'room_state':
        this.roomState.set(message.state);
        break;
      case 'private_hand':
        this.hand.set(message.cards);
        break;
      case 'action_rejected':
        this.rejected.set(message.message);
        break;
      case 'player_joined':
      case 'player_left':
      case 'trick_completed':
      case 'round_completed':
        break;
    }
  }

  private send(payload: Record<string, unknown>): void {
    this.rejected.set(null);
    if (this.socket?.readyState !== WebSocket.OPEN) {
      this.setStatus('Socket is not connected');
      return;
    }
    this.socket.send(JSON.stringify(payload));
  }

  private websocketBase(): string {
    return this.serverBase.replace(/^http/, 'ws').replace(/\/$/, '');
  }

  private persistServerBase(): void {
    this.serverBase = this.serverBase.replace(/\/$/, '');
    localStorage.setItem(SERVER_KEY, this.serverBase);
  }

  private setStatus(status: string): void {
    this.status = status;
  }
}
