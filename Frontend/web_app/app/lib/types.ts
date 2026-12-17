// Shapes returned by the FastAPI backend (Backend/FastAPI_WebAuth/Routes/app_routes/Whatsapp_configs.py).

export type RelationshipId = "auto" | "boss" | "family" | "love" | "friend" | "respect" | "normal";
export type IndianStyle = "auto" | "on" | "off";

export type Tone = {
  id: string;
  title: string;
  icon: string;
  group: "everyday" | "playful" | "desi";
  indian: boolean;
  description: string;
};

export type Catalog = {
  tones: Tone[];
  languages: { id: string; label: string }[];
  relationships: { id: Exclude<RelationshipId, "auto">; label: string; icon: string; description: string }[];
};

export type Contact = {
  whatsappNumber: string;
  contactName: string;
  relationship: Exclude<RelationshipId, "auto">;
  relationshipLabel: string;
  relationshipAuto: boolean;
  chatCount: number;
  memoryCount: number;
  hasCustomConfig: boolean;
  toneStyle: string; // "global" when the contact has no override
  learnStyle: boolean;
  learnedMessages: number;
  learnedConfidence: number; // 0..1
  indian: boolean;
  lastMessage: string;
  updatedAt: string | null;
};

export type ContactConfig = {
  whatsappNumber: string;
  contactName: string;
  enabled: boolean;
  toneStyle: string;
  relationship: RelationshipId;
  learnStyle: boolean;
  indianStyle: IndianStyle;
  task: string;
  notes: string;
  // Per-contact overrides set by older versions of the dashboard. Passed through untouched when saving.
  language?: unknown;
  roleIdentity?: unknown;
  memoryContext?: unknown;
  rulesInstructions?: unknown;
  responseStyle?: unknown;
};

export type MemoryItem = {
  id: number;
  whatsappNumber: string;
  memoryText: string;
  kind: "fact" | "event" | "commitment" | "episode" | "note" | "turn" | string;
  importance: number;
  pinned: boolean;
  hits: number;
  source: "contact" | "owner" | "legacy" | string;
  embeddingSource: string;
  createdAt: string | null;
  lastSeenAt: string | null;
  expiresAt: string | null;
  score?: number;
  alwaysOn?: boolean;
};

export type MemoryStats = {
  total: number;
  byKind: Record<string, number>;
  pinned: number;
  legacyTurns: number;
  contacts: number;
  embeddingEngines: Record<string, number>;
  engine: { source: string; neural: boolean };
};

export type SideStyle = {
  messageCount: number;
  language: string;
  languageMix: Record<string, number>;
  avgWords: number;
  emojiRate: number;
  topEmojis: string[];
  formality: number;
  lowercase: boolean;
  addressTerms: string[];
  slangTerms: string[];
  shortForms: string[];
};

export type StyleProfile = SideStyle & {
  confidence: number;
  targetReplyWords: number;
  summary: string;
  ownerStyle: SideStyle;
  ownerConfidence: number;
};

export type StyleExample = {
  id: number;
  contactSays: string;
  youReply: string;
  source: "auto" | "taught";
  createdAt?: string | null;
};

export type PreviewResult = {
  tone: string;
  relationship: string;
  relationshipLabel: string;
  indian: boolean;
  reply: string | null;
  llm: boolean;
  prompt: string;
  promptChars: number;
  error: string | null;
};

export type Health = {
  ok: boolean;
  database: boolean;
  llm: boolean;
  embeddings: { source: string; neural: boolean };
};
