/**
 * TraceLab API Client
 *
 * Handles all HTTP communication with the TraceLab API.
 * Supports both JWT token and API key authentication.
 */

import { currentClientString } from './client-string.js';
import { currentToolCall, TOOL_CALL_HEADER } from './tool-call.js';

export interface TraceLabConfig {
  baseUrl: string;
  token?: string;
  apiKey?: string;
}

export interface RetrievalQuery {
  query: string;
  top_k?: number;
  project_id?: string;
  document_id?: string;
  source_type?: string;
  document_types?: string[];
  source_types?: string[];
  date_from?: string;
  date_to?: string;
  tags?: string[];
}

export interface PEDRQuery { query: string; top_k: number; project_id?: string; source_type?: string; date_from?: string; date_to?: string; enable_graph: boolean }
export interface PEDRResponse { results: (RetrievedChunk & Record<string, unknown>)[]; metadata: Record<string, unknown> }

// MCP-6: corpus Q&A through QA-1's one Q&A service (POST /search/ask).
export interface AskQuery { project_id: string; question: string; max_tokens?: number }
export interface AskCitation { chunk_id: string; document_id: string; document_name: string; chunk_index: number | null; snippet: string | null; href: string }
export interface AskResponse { answer: string; passages: { text: string; citations: string[] }[]; citations: AskCitation[]; no_evidence: boolean; model: string | null }

export interface RetrievedChunk {
  chunk_id: string;
  content: string;
  document_id?: string;
  project_id?: string;
  chunk_index?: number;
  source_type?: string;
  document_type?: string;
  collection_date?: string;
  tags?: string[];
  score: number;
  quality_score?: number;
  quality_gates_passed?: number;
  quality_gates_total?: number;
}

export interface RetrievalResponse {
  results: RetrievedChunk[];
}

export interface Project {
  id: string;
  name: string;
  description?: string;
  research_type?: string;
  methodology?: string;
  status?: string;
  quality_score?: number;
  workspace_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreate {
  name: string;
  description?: string;
  research_type?: string;
  methodology?: string;
  status?: string;
  workspace_id?: string;
}

export interface ProjectUpdate {
  name?: string;
  description?: string;
  research_type?: string;
  methodology?: string;
  status?: string;
}

export interface ProjectStats {
  project_id: string;
  name: string;
  document_count: number;
  chunk_count: number;
  report_count: number;
  total_tokens: number;
  last_updated?: string;
}

export interface PaginatedResponse<T> {
  data: T[];
  pagination: {
    page: number;
    page_size: number;
    total: number;
    pages: number;
  };
}

export interface Collection {
  instructions?: string | null;
  id: string;
  name: string;
  description?: string;
  created_at: string;
  updated_at: string;
  item_count: number;
}

export interface CollectionItem {
  id: string;
  collection_id: string;
  chunk_id: string;
  notes?: string;
  added_at: string;
  chunk_content?: string;
  document_id?: string;
}

export interface CollectionDetail extends Collection {
  items: CollectionItem[];
}

export interface CollectionListResponse {
  data: Collection[];
  total: number;
}

export interface CollectionCreate {
  instructions?: string | null;
  name: string;
  description?: string;
}

export interface CollectionItemCreate {
  chunk_id: string;
  notes?: string;
}

export interface SynthesizeRequest {
  collection_id: string;
  prompt?: string;
  format?: 'markdown' | 'summary' | 'report';
  save_as_report?: boolean;
  report_title?: string;
  project_id?: string;
}

export interface SynthesizeResponse {
  content: string;
  citations: Array<{
    chunk_id: string;
    document_id?: string;
    excerpt: string;
  }>;
  report_id?: string;
}

// Report types
export interface ReportCreate {
  title: string;
  collection_id?: string;
  chunk_ids?: string[];
  project_id?: string;
  prompt?: string;
  format?: 'summary' | 'report' | 'bullets' | 'markdown';
}

export interface ReportCitation {
  chunk_id: string;
  document_id?: string;
  excerpt: string;
}

export interface Report {
  origin: 'mission' | 'written' | 'librarian' | 'agent_brief';
  origin_label?: string | null;
  origin_href?: string | null;
  project_name?: string | null;
  id: string;
  title: string;
  content: string;
  citations: ReportCitation[];
  tokens_used: number;
  status: string;
  created_at: string;
}

export interface ReportSource {
  id: string;
  report_id: string;
  source_type: string;
  source_id: string | null;
  name?: string;
  href?: string | null;
  added_at: string;
}

export interface ReportDetail extends Report {
  project_id?: string;
  report_type: string;
  prompt?: string;
  chunk_count: number;
  sources: ReportSource[];
  updated_at: string;
}

export interface ReportListItem {
  origin: Report['origin'];
  origin_label?: string | null;
  origin_href?: string | null;
  project_name?: string | null;
  id: string;
  title: string;
  status: string;
  report_type: string;
  tokens_used: number;
  chunk_count: number;
  project_id?: string;
  created_at: string;
  updated_at: string;
}

export interface ReportListResponse {
  items: ReportListItem[];
  total: number;
  page: number;
  page_size: number;
}

// Document upload types
export interface DocumentUploadRequest {
  name: string;
  content: string; // base64 encoded file content
  content_type: string; // MIME type
  project_id: string;
  description?: string;
}

export interface DocumentUploadResponse {
  id: string;
  name: string;
  project_id: string;
  file_type: string;
  file_size: number;
  mime_type: string;
  processed: boolean;
  validation_status: string;
  created_at: string;
}

// Document retrieval types
export interface DocumentChunk {
  id: string;
  document_id: string;
  chunk_index: number;
  content: string;
  embedding_id?: string;
  token_count?: number;
  start_char?: number;
  end_char?: number;
  created_at: string;
}

export interface Document {
  id: string;
  project_id: string;
  name: string;
  file_type?: string;
  file_size?: number;
  mime_type?: string;
  source_type?: string;
  uploaded_at: string;
  processed: boolean;
  chunked: boolean;
  embedded: boolean;
  validation_status: string;
  chunk_count?: number;
  total_tokens?: number;
  word_count?: number;
  preview?: string;
  chunks?: DocumentChunk[];
}

/**
 * A document's stored text, from GET /documents/{id}/content.
 *
 * An API that can answer in parts returns `total_characters`, `offset` and
 * `next_offset`, all counted in characters of the stored text as the API counts
 * them (code points, not UTF-16 units). An older API returns the whole text and
 * none of the three.
 */
export interface DocumentContentResponse {
  id: string;
  name: string;
  mime_type?: string | null;
  source_origin?: string | null;
  content: string | null;
  total_characters?: number;
  offset?: number;
  next_offset?: number | null;
}

// Mission types
export interface MissionReference {
  title?: string;
  url?: string;
  [key: string]: unknown;
}

// Mission-authoring fields consumed by DeepSearch's contract compiler (T40.1/T40.2).
export interface MissionAuthoringFields {
  background?: string | null;
  focus?: string | null;
  references?: MissionReference[] | null;
  required_entities?: string[] | null;
  excluded_entities?: string[] | null;
  expected_output_schema?: Record<string, unknown> | null;
  coverage_thresholds?: Record<string, unknown> | null;
  validation_thresholds?: Record<string, unknown> | null;
  deliverable_format?: string | null;
  max_loops?: number | null;
  min_loops?: number | null;
  constraints?: string[] | null;
}

export interface Mission extends MissionAuthoringFields {
  id: string;
  mission_id: string;
  title: string;
  objective: string;
  success_criteria: string[];
  project_id?: string;
  context?: Record<string, unknown> | null;
  deliverables?: string[];
  research_phases?: Record<string, unknown>;
  tags?: string[];
  metadata?: Record<string, unknown>;
  status: 'draft' | 'queued' | 'in_progress' | 'completed' | 'blocked' | 'cancelled' | 'validation_failed';
  queued_at?: string;
  started_at?: string;
  completed_at?: string;
  deepsearch_job_id?: string;
  execution_metadata?: Record<string, unknown>;
  result_document_ids?: string[];
  result_report_id?: string;
  result_markdown?: string;
  result_protocol?: Record<string, unknown>;
  error_message?: string;
  created_at: string;
  updated_at: string;
  created_by?: string;
}

export interface MissionCreate extends MissionAuthoringFields {
  mission_id: string;
  title: string;
  objective: string;
  success_criteria: string[];
  project_id?: string;
  context?: Record<string, unknown> | null;
  deliverables?: string[];
  research_phases?: Record<string, unknown>;
  tags?: string[];
  metadata?: Record<string, unknown>;
  status?: string;
}

export interface MissionUpdate extends MissionAuthoringFields {
  // T41.5: project_id is mutable post-create. Server validates target exists.
  project_id?: string;
  title?: string;
  objective?: string;
  success_criteria?: string[];
  context?: Record<string, unknown> | null;
  deliverables?: string[];
  research_phases?: Record<string, unknown>;
  tags?: string[];
  metadata?: Record<string, unknown>;
  status?: string;
}

export interface MissionListResponse {
  data: Mission[];
  pagination: {
    page: number;
    page_size: number;
    total: number;
    pages: number;
  };
}

export interface MissionSubmitResponse {
  warnings?: Array<{ rule: string; field: string; message: string; suggestion?: string | null }>;
  status: string;
  mode: string;
  mission_id: string;
  uuid: string;
  message: string;
  job_id?: string;
}

export interface MissionStatusResponse {
  id: string;
  mission_id: string;
  status: Mission['status'];
  progress_percent?: number | null;
  current_phase?: string | null;
  queued_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  deepsearch_job_id?: string | null;
  deepsearch_attempt_count: number;
  lease_expires_at?: string | null;
  result_document_ids: string[];
  result_report_id?: string | null;
  materialization_pending: boolean;
  materialization_status?: string | null;
  materialization_attempt_count: number;
  materialization_error?: string | null;
  search_ready: boolean;
}

// Evidence Ledger types (LEDGER-1)
export type EvidenceDisposition =
  | 'supporting'
  | 'contradicting'
  | 'rejected'
  | 'background';

export type EvidenceOrigin = 'mcp-agent' | 'deepsearch-worker';

export interface EvidenceCaptureItem {
  claim: string;
  summary?: string;
  source_url: string;
  snippet?: string;
  query?: string;
  disposition: EvidenceDisposition;
  tags?: string[];
}

export interface EvidenceCaptureRequest {
  project_id: string;
  session_key: string;
  mission_id?: string;
  entries: EvidenceCaptureItem[];
}

export interface EvidenceEntry {
  id: string;
  project_id: string;
  mission_id: string | null;
  session_key: string;
  origin: EvidenceOrigin;
  claim: string;
  summary: string | null;
  source_url: string;
  source_id: string;
  source_sighting_count: number;
  snippet: string | null;
  query: string | null;
  disposition: EvidenceDisposition;
  tags: string[];
  owner_id: string | null;
  workspace_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvidenceCaptureResponse {
  entries: EvidenceEntry[];
  count: number;
}

export interface EvidenceNoteRequest {
  project_id: string;
  session_key: string;
  content: string;
  mission_id?: string;
  tags?: string[];
}

export interface EvidenceNote {
  id: string;
  project_id: string;
  mission_id: string | null;
  session_key: string;
  origin: EvidenceOrigin;
  note_key: string;
  content: string;
  tags: string[];
  owner_id: string | null;
  workspace_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvidenceListRequest {
  tag?: string;
  created_from?: string;
  created_until?: string;
  source_id?: string;
  report_id?: string;
  document_id?: string;
  project_id: string;
  session_key?: string;
  mission_id?: string;
  disposition?: EvidenceDisposition;
  page?: number;
  page_size?: number;
}

export interface EvidenceListResponse {
  entries: EvidenceEntry[];
  notes: EvidenceNote[];
  entry_total: number;
  note_total: number;
  page: number;
  page_size: number;
}

export interface EvidenceSearchRequest extends EvidenceListRequest {
  q: string;
}

export interface EvidenceSearchResponse {
  entries: EvidenceEntry[];
  total: number;
  page: number;
  page_size: number;
}

export interface EvidencePromoteRequest {
  project_id: string;
  session_key: string;
  target?: 'report' | 'document';
  title?: string;
}

export interface EvidencePromoteResponse {
  project_id: string;
  session_key: string;
  target: 'report' | 'document';
  report_id: string;
  document_id: string | null;
  title: string;
  entry_count: number;
  note_count: number;
  status: 'created' | 'completed';
}

export class TraceLabAPIError extends Error {
  constructor(
    message: string,
    public statusCode: number,
    public response?: unknown
  ) {
    super(message);
    this.name = 'TraceLabAPIError';
  }
}

export interface PageQuery { page?: number; page_size?: number }
export interface ReadEntity { id: string; [field: string]: unknown }
export interface HrefEntity extends ReadEntity { href: string }
export interface HomeSection<T> { total: number; items: T[] }
export interface HomeMission extends ReadEntity { evidence_href?: string | null; report_id?: string | null }
export type ActivityType = 'mission' | 'report' | 'evidence';
export interface ActivityItem extends HrefEntity {
  type: ActivityType;
  title: string;
  subtitle: string | null;
  status: string | null;
  occurred_at: string;
  new: boolean;
  viewed: boolean;
}
export interface ActivityPage {
  generated_at: string;
  refresh_seconds: number;
  page: number;
  page_size: number;
  total: number;
  new_total: number;
  items: ActivityItem[];
}
export interface ActivitySummary { generated_at: string; new_total: number; by_type: Record<string, number>; completed_missions_new: number }
export type MissionSort = 'created_desc' | 'created_asc' | 'updated_desc' | 'updated_asc';
/** One group of counted calls in a week of the usage review. */
export interface UsageCallGroup {
  calls: number;
  succeeded: number;
  /** The kinds that were called. A kind nobody called is left out. */
  by_kind: Record<string, number>;
  /** The ten busiest clients. A name is what the API kept of the name the caller sent. */
  by_client: { client: string | null; calls: number }[];
  /** How many more client names there were, and the calls made under them. */
  other_clients: { names: number; calls: number };
}
export interface UsageWeek {
  start: string;
  end: string;
  complete: boolean;
  /**
   * False when counting began after the week did, or its oldest rows have gone: its calls
   * and figures are then of a part of the week. True does not prove every call was counted.
   */
  counted_from_start: boolean;
  agents: UsageCallGroup;
  service_account: UsageCallGroup;
  benchmark: UsageCallGroup;
  /** The agents' calls in each row that `table_rows` defines, under the row's name. */
  rows: Record<string, number>;
  mission_waits: { missions: number; status_requests: number; tool_calls: number; tool_calls_per_mission: number | null };
  tokens: { kind: string; records: number; total_tokens: number }[];
  research_starts: { mission_submits: number; evidence_sessions: number; total: number };
  recall_before_research: { starts: number; preceded_by_recall: number; share: number | null };
  ledger_recall_per_research_start: { ledger_searches_with_results: number; research_starts: number; per_research_start: number | null };
}
export interface UsageReview {
  generated_at: string;
  counted_since: string | null;
  kept_days: number;
  query_text_stored: boolean;
  /** The rows of the table of one week of calls, said once for every week. */
  table_rows: { row: string; label: string; kinds: string[] }[];
  weeks: UsageWeek[];
}
export interface HomeSnapshot {
  missions: { total: number; by_status: Record<string, number> };
  activity: ActivityPage;
  active_runs: HomeSection<HomeMission>;
  recent_reports: HomeSection<HrefEntity>;
  recent_projects: HomeSection<HrefEntity>;
  favorites: HomeSection<HrefEntity>;
  evidence_activity: HomeSection<{ href: string; project_id: string; mission_id?: string | null }>;
  [field: string]: unknown;
}
export type NavigationEntityType = 'project' | 'document' | 'mission' | 'report' | 'collection' | 'evidence';
export interface NavigationQuery extends PageQuery { q: string; entity_type?: NavigationEntityType }
export interface NavigationResponse {
  query: string;
  groups: { entity_type: NavigationEntityType; total: number; page: number; page_size: number; items: HrefEntity[] }[];
}
export interface DocumentListQuery extends PageQuery { project_id?: string; processed?: boolean; search?: string }
export interface CollectionDocumentPage extends PageQuery { items: ReadEntity[]; total: number }
export interface CollectionMissionSeed {
  collection_id: string;
  project_id?: string | null;
  references: { document_id: string; href: string; url?: string; [field: string]: unknown }[];
  [field: string]: unknown;
}
export interface EvidenceDetail { entry: EvidenceEntry; links: HrefEntity[] }
export interface MissionEvent { mission_id?: string; [field: string]: unknown }
export interface GraphNeighborhoodQuery { root_type: NavigationEntityType; root_id: string; depth: 1 | 2; per_relation_limit: number; max_nodes: number }
export interface GraphNode extends ReadEntity { key: string; type: NavigationEntityType; title: string; href: string }
export interface GraphNeighborhood {
  root: GraphNode;
  nodes: GraphNode[];
  edges: { from: string; to: string; relation: string; basis: string }[];
  groups: { from_key: string; relation: string; target_type: NavigationEntityType; total: number; shown: number }[];
  truncated: boolean;
}
export interface ReportPromotionResponse { document_id: string; document_name: string; status: string; message: string; chunk_count?: number | null }
export interface CollectionUpdate { name?: string; description?: string; instructions?: string }
export interface ReportUpdate { title?: string; status?: 'draft' | 'final' }

function readQueryParams(options: object): URLSearchParams {
  return new URLSearchParams(Object.entries(options).filter(([, value]) => value !== undefined).map(([key, value]): [string, string] => [key, String(value)]));
}

export class TraceLabClient {
  private baseUrl: string;
  /** The credential's header, if there is a credential. Everything else is set per request. */
  private credential: Record<string, string> = {};

  constructor(config: TraceLabConfig) {
    this.baseUrl = config.baseUrl.replace(/\/$/, '');

    if (config.token) {
      this.credential['Authorization'] = `Bearer ${config.token}`;
    } else if (config.apiKey) {
      this.credential['X-API-Key'] = config.apiKey;
    }
  }

  /**
   * The headers of one request: who is calling and, inside a tool call, which one.
   *
   * They are built for each request because both can change after this client is made:
   * the host agent is known only once the MCP handshake is over, and each tool call has
   * its own id. An upload passes `json: false` and leaves the content type to fetch,
   * which adds the multipart boundary.
   */
  private headersFor({ json }: { json: boolean }): Record<string, string> {
    const headers: Record<string, string> = {};
    if (json) headers['Content-Type'] = 'application/json';
    headers['User-Agent'] = currentClientString();
    Object.assign(headers, this.credential);
    const toolCall = currentToolCall();
    if (toolCall) headers[TOOL_CALL_HEADER] = toolCall;
    return headers;
  }

  private async request<T>(
    method: string,
    path: string,
    body?: unknown,
    rawText = false
  ): Promise<T> {
    const url = `${this.baseUrl}${path}`;

    const options: RequestInit = {
      method,
      headers: this.headersFor({ json: true }),
    };

    if (body) {
      options.body = JSON.stringify(body);
    }

    const response = await fetch(url, options);

    if (!response.ok) {
      const text = await response.text();
      let errorBody: unknown;
      try {
        errorBody = JSON.parse(text);
      } catch {
        errorBody = text;
      }

      throw new TraceLabAPIError(
        `API request failed: ${response.status} ${response.statusText}`,
        response.status,
        errorBody
      );
    }

    // Handle non-JSON responses (like markdown exports)
    const contentType = response.headers.get('content-type');
    if (rawText || contentType?.includes('text/markdown') || contentType?.includes('text/plain')) {
      const text = await response.text();
      return text as unknown as T;
    }

    const json = await response.json();
    return json as T;
  }

  async searchPedr(query: PEDRQuery): Promise<PEDRResponse> {
    return this.request<PEDRResponse>('POST', '/api/v1/pedr/search', query);
  }

  async askQuestion(query: AskQuery): Promise<AskResponse> {
    return this.request<AskResponse>('POST', '/api/v1/search/ask', query);
  }

  async getHome(): Promise<HomeSnapshot> {
    return this.request<HomeSnapshot>('GET', '/api/v1/home');
  }

  async getFavorites(options: PageQuery & { project_id?: string }): Promise<HomeSection<HrefEntity>> {
    return this.request<HomeSection<HrefEntity>>('GET', `/api/v1/home/favorites?${readQueryParams(options)}`);
  }

  async navigate(options: NavigationQuery): Promise<NavigationResponse> {
    return this.request<NavigationResponse>('GET', `/api/v1/navigation/search?${readQueryParams(options)}`);
  }

  async getEvidence(entryId: string): Promise<EvidenceDetail> {
    return this.request<EvidenceDetail>('GET', `/api/v1/evidence/${entryId}`);
  }

  async listDocuments(options: DocumentListQuery): Promise<PaginatedResponse<Document>> {
    return this.request<PaginatedResponse<Document>>('GET', `/api/v1/documents?${readQueryParams(options)}`);
  }

  async getProject(projectId: string): Promise<Project> {
    return this.request<Project>('GET', `/api/v1/projects/${projectId}`);
  }

  async getCollectionDocuments(collectionId: string, options: PageQuery): Promise<CollectionDocumentPage> {
    return this.request<CollectionDocumentPage>('GET', `/api/v1/collections/${collectionId}/documents?${readQueryParams(options)}`);
  }

  async getCollectionMissionSeed(collectionId: string): Promise<CollectionMissionSeed> {
    return this.request<CollectionMissionSeed>('GET', `/api/v1/collections/${collectionId}/mission-seed`);
  }

  async getMissionLogs(missionId: string, limit: number): Promise<ReadEntity[]> {
    return this.request<ReadEntity[]>('GET', `/api/v1/missions/${missionId}/logs?limit=${limit}`);
  }

  async getMissionEvents(options: { mission_id?: string; limit: number }): Promise<MissionEvent[]> {
    return this.request<MissionEvent[]>('GET', `/api/v1/missions/events/recent?${readQueryParams(options)}`);
  }

  // Sprint 52 surface reads (MCP-2). Home, activity and evidence routes reject
  // service principals: a human credential is required.
  async getNeighborhood(options: GraphNeighborhoodQuery): Promise<GraphNeighborhood> {
    return this.request<GraphNeighborhood>('GET', `/api/v1/graph/neighborhood?${readQueryParams(options)}`);
  }

  // ACT-1 (decision #459): the recency-ordered activity stream that replaced the
  // inbox, attention and saved mission views. PUT /activity/viewed stays REST/UI-only.
  async getActivity(options: PageQuery): Promise<ActivityPage> {
    return this.request<ActivityPage>('GET', `/api/v1/activity?${readQueryParams(options)}`);
  }

  async getActivitySummary(): Promise<ActivitySummary> {
    return this.request<ActivitySummary>('GET', '/api/v1/activity/summary');
  }

  /** The weekly review of the calls agents made. The API gives it to an administrator only. */
  async getUsageReview(options: { weeks?: number; start?: string } = {}): Promise<UsageReview> {
    const query = readQueryParams(options).toString();
    return this.request<UsageReview>('GET', `/api/v1/admin/stats/usage-review${query ? `?${query}` : ''}`);
  }

  // Non-destructive actions on research objects (MCP-2). Each mirrors the
  // exact REST route the UI calls; per-user acknowledgements and deletes stay
  // REST/UI-only by decision #426.
  async cancelMission(missionId: string): Promise<Mission> {
    return this.request<Mission>('PATCH', `/api/v1/missions/${missionId}`, { status: 'cancelled' });
  }

  async promoteMissionReport(missionId: string): Promise<ReportPromotionResponse> {
    return this.request<ReportPromotionResponse>('POST', `/api/v1/missions/${missionId}/promote-report`);
  }

  async processDocument(documentId: string): Promise<Record<string, unknown>> {
    return this.request<Record<string, unknown>>('POST', `/api/v1/documents/${documentId}/process`, {});
  }

  async updateCollection(collectionId: string, data: CollectionUpdate): Promise<Collection> {
    return this.request<Collection>('PUT', `/api/v1/collections/${collectionId}`, data);
  }

  async addDocumentToCollection(collectionId: string, documentId: string): Promise<ReadEntity> {
    return this.request<ReadEntity>('POST', `/api/v1/collections/${collectionId}/documents`, { document_id: documentId });
  }

  async updateReport(reportId: string, data: ReportUpdate): Promise<ReportDetail> {
    return this.request<ReportDetail>('PUT', `/api/v1/reports/${reportId}`, data);
  }

  /**
   * Search for relevant chunks via semantic search
   */
  async searchKnowledge(query: RetrievalQuery): Promise<RetrievalResponse> {
    return this.request<RetrievalResponse>(
      'POST',
      '/api/v1/retrieval/search',
      query
    );
  }

  /**
   * List all projects
   */
  async listProjects(
    page = 1,
    pageSize = 20,
    search?: string
  ): Promise<PaginatedResponse<Project>> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (search) {
      params.set('search', search);
    }
    return this.request<PaginatedResponse<Project>>(
      'GET',
      `/api/v1/projects?${params}`
    );
  }

  /**
   * List all collections
   */
  async listCollections(options: PageQuery & { project_id?: string } = {}): Promise<CollectionListResponse> {
    const query = readQueryParams(options).toString();
    return this.request<CollectionListResponse>('GET', `/api/v1/collections${query ? `?${query}` : ''}`);
  }

  /**
   * Get a collection with its chunks
   */
  async getCollection(collectionId: string): Promise<CollectionDetail> {
    return this.request<CollectionDetail>(
      'GET',
      `/api/v1/collections/${collectionId}`
    );
  }

  /**
   * Export a collection as markdown
   */
  async exportCollection(collectionId: string): Promise<string> {
    return this.request<string>(
      'GET',
      `/api/v1/collections/${collectionId}/export`
    );
  }

  /**
   * Create a new collection
   */
  async createCollection(data: CollectionCreate): Promise<Collection> {
    return this.request<Collection>('POST', '/api/v1/collections', data);
  }

  /**
   * Add a chunk to a collection
   */
  async addToCollection(
    collectionId: string,
    data: CollectionItemCreate
  ): Promise<CollectionItem> {
    return this.request<CollectionItem>(
      'POST',
      `/api/v1/collections/${collectionId}/chunks`,
      data
    );
  }

  /**
   * Synthesize content from a collection
   * Note: This endpoint may not be available until B14.2 is implemented
   */
  async synthesize(data: SynthesizeRequest): Promise<SynthesizeResponse> {
    return this.request<SynthesizeResponse>('POST', '/api/v1/synthesize', data);
  }

  /**
   * Create a new report by synthesizing from collection or chunks
   */
  async createReport(data: ReportCreate): Promise<Report> {
    return this.request<Report>('POST', '/api/v1/reports', data);
  }

  /**
   * List reports with optional filtering
   */
  async listReports(
    page = 1,
    pageSize = 20,
    projectId?: string,
    status?: string,
    origins?: Report['origin'][]
  ): Promise<ReportListResponse> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (projectId) {
      params.set('project_id', projectId);
    }
    if (status) {
      params.set('status', status);
    }
    origins?.forEach(origin => params.append('origin', origin));
    return this.request<ReportListResponse>(
      'GET',
      `/api/v1/reports?${params}`
    );
  }

  /**
   * Get a single report with full details
   */
  async getReport(reportId: string): Promise<ReportDetail> {
    return this.request<ReportDetail>('GET', `/api/v1/reports/${reportId}`);
  }

  /**
   * Export a report as markdown text
   * For MVP, returns the content field directly
   */
  async exportReport(reportId: string, format?: 'md' | 'json' | 'txt'): Promise<string> {
    if (format !== undefined) {
      // Preserve the export's bytes, including JSON whitespace and authored URLs.
      return this.request<string>('GET', `/api/v1/reports/${reportId}/export?format=${format}`, undefined, true);
    }
    const report = await this.getReport(reportId);
    return report.content;
  }

  /**
   * Upload a document to TraceLab
   * Accepts base64 encoded content and sends as multipart/form-data
   */
  async uploadDocument(data: DocumentUploadRequest): Promise<DocumentUploadResponse> {
    const url = `${this.baseUrl}/api/v1/documents/upload?project_id=${encodeURIComponent(data.project_id)}`;

    // Decode base64 content to binary
    const binaryContent = Buffer.from(data.content, 'base64');

    // Create a Blob from the binary content
    const blob = new Blob([binaryContent], { type: data.content_type });

    // Create FormData with the file
    const formData = new FormData();
    formData.append('file', blob, data.name);

    // No content type here: fetch sets it, with the multipart boundary.
    const response = await fetch(url, {
      method: 'POST',
      headers: this.headersFor({ json: false }),
      body: formData,
    });

    if (!response.ok) {
      let errorBody: unknown;
      try {
        errorBody = await response.json();
      } catch {
        errorBody = await response.text();
      }

      throw new TraceLabAPIError(
        `Upload failed: ${response.status} ${response.statusText}`,
        response.status,
        errorBody
      );
    }

    return (await response.json()) as DocumentUploadResponse;
  }

  /**
   * Create a new project
   */
  async createProject(data: ProjectCreate): Promise<Project> {
    return this.request<Project>('POST', '/api/v1/projects', data);
  }

  /**
   * Update an existing project
   */
  async updateProject(projectId: string, data: ProjectUpdate): Promise<Project> {
    return this.request<Project>('PUT', `/api/v1/projects/${projectId}`, data);
  }

  /**
   * Get aggregated statistics for a project
   */
  async getProjectStats(projectId: string): Promise<ProjectStats> {
    return this.request<ProjectStats>('GET', `/api/v1/projects/${projectId}/stats`);
  }

  // ============================================
  // Document Methods
  // ============================================

  /**
   * Get a document by ID with metadata and optional chunks
   */
  async getDocument(documentId: string): Promise<Document> {
    return this.request<Document>('GET', `/api/v1/documents/${documentId}`);
  }

  /**
   * Get a document's stored text, from `offset` and at most `limit` characters long
   */
  async getDocumentContent(
    documentId: string,
    offset = 0,
    limit?: number
  ): Promise<DocumentContentResponse> {
    const params = new URLSearchParams({ offset: String(offset) });
    if (limit !== undefined) params.set('limit', String(limit));
    return this.request<DocumentContentResponse>(
      'GET',
      `/api/v1/documents/${documentId}/content?${params}`
    );
  }

  // ============================================
  // Mission Methods
  // ============================================

  /**
   * List missions with optional filtering
   */
  async listMissions(
    page = 1,
    pageSize = 20,
    status?: string,
    projectId?: string,
    sort?: MissionSort
  ): Promise<MissionListResponse> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (status) {
      params.set('status', status);
    }
    if (projectId) {
      params.set('project_id', projectId);
    }
    // ACT-1: sort is appended last, exactly as the UI does; omitted keeps the URL unchanged.
    if (sort !== undefined) params.set('sort', sort);
    return this.request<MissionListResponse>(
      'GET',
      `/api/v1/missions?${params}`
    );
  }

  /**
   * Get a single mission by ID
   */
  async getMission(missionId: string): Promise<Mission> {
    return this.request<Mission>('GET', `/api/v1/missions/${missionId}`);
  }

  /**
   * Create a new mission
   */
  async createMission(data: MissionCreate): Promise<Mission> {
    return this.request<Mission>('POST', '/api/v1/missions', data);
  }

  /**
   * Update an existing mission
   */
  async updateMission(missionId: string, data: MissionUpdate): Promise<Mission> {
    return this.request<Mission>('PATCH', `/api/v1/missions/${missionId}`, data);
  }

  /**
   * Submit a mission for execution (sets status to queued)
   * In worker mode, the DeepSearch worker will poll and pick it up
   */
  async submitMission(missionId: string): Promise<MissionSubmitResponse> {
    return this.request<MissionSubmitResponse>(
      'POST',
      `/api/v1/missions/${missionId}/submit`
    );
  }

  /**
   * Get the current status of a mission
   */
  async getMissionStatus(missionId: string): Promise<MissionStatusResponse> {
    return this.request<MissionStatusResponse>(
      'GET',
      `/api/v1/missions/${missionId}/status`
    );
  }

  /**
   * Fetch the compiled DeepSearch contract preview for a mission (T40.4).
   * Read-only — does not change mission state.
   */
  async previewMissionContract(missionId: string): Promise<MissionContractPreview> {
    return this.request<MissionContractPreview>(
      'GET',
      `/api/v1/missions/${missionId}/contract-preview`
    );
  }

  // ============================================
  // Evidence Ledger Methods
  // ============================================

  /** Batch-capture sourced evidence for an agent session. */
  async captureEvidence(data: EvidenceCaptureRequest): Promise<EvidenceCaptureResponse> {
    return this.request<EvidenceCaptureResponse>(
      'POST',
      '/api/v1/evidence/capture',
      data
    );
  }

  /** Create or replace one keyed working note for an agent session. */
  async putEvidenceNote(
    noteKey: string,
    data: EvidenceNoteRequest
  ): Promise<EvidenceNote> {
    const normalizedNoteKey = noteKey.trim();
    if (!normalizedNoteKey) {
      throw new TypeError('note_key cannot be empty or whitespace');
    }
    if (normalizedNoteKey === '.' || normalizedNoteKey === '..') {
      throw new TypeError('note_key cannot be "." or ".."');
    }
    return this.request<EvidenceNote>(
      'PUT',
      `/api/v1/evidence/notes/${encodeURIComponent(normalizedNoteKey)}`,
      data
    );
  }

  /** List evidence entries and notes within one project. */
  async listEvidence(data: EvidenceListRequest): Promise<EvidenceListResponse> {
    const params = evidenceQueryParams(data);
    return this.request<EvidenceListResponse>('GET', `/api/v1/evidence?${params}`);
  }

  /** Search evidence claims within one project. */
  async searchEvidence(data: EvidenceSearchRequest): Promise<EvidenceSearchResponse> {
    const params = evidenceQueryParams(data, data.q);
    return this.request<EvidenceSearchResponse>(
      'GET',
      `/api/v1/evidence/search?${params}`
    );
  }

  /** Promote one session's evidence into a durable report or document. */
  async promoteEvidence(data: EvidencePromoteRequest): Promise<EvidencePromoteResponse> {
    return this.request<EvidencePromoteResponse>(
      'POST',
      '/api/v1/evidence/promote',
      data
    );
  }
}

function evidenceQueryParams(data: EvidenceListRequest, query?: string): URLSearchParams {
  const params = new URLSearchParams({ project_id: data.project_id });
  if (query !== undefined) params.set('q', query);
  if (data.session_key !== undefined) params.set('session_key', data.session_key);
  if (data.mission_id !== undefined) params.set('mission_id', data.mission_id);
  if (data.disposition !== undefined) params.set('disposition', data.disposition);
  for (const field of ['tag', 'created_from', 'created_until', 'source_id', 'report_id', 'document_id'] as const) {
    if (data[field] !== undefined) params.set(field, data[field]);
  }
  if (data.page !== undefined) params.set('page', String(data.page));
  if (data.page_size !== undefined) params.set('page_size', String(data.page_size));
  return params;
}

export interface AuthoredScope {
  version: "authored-scope-v1";
  reference_urls: string[];
  restriction: "unrestricted" | "domains" | "exact_pages";
  allowed_urls: string[];
  allowed_domains: string[];
  min_words: number | null;
  max_words: number | null;
  max_sources: number | null;
}

export interface MissionContractPreview {
  contract_id?: string;
  canonical_contract_id?: string;
  canonical_contract_sha256?: string;
  compiler_semantic_revision?: number;
  compiler_source_revision?: string;
  authored_scope?: AuthoredScope;

  mission_id: string;
  mission_uuid: string;
  project_id?: string | null;
  contract_version: string;
  compiler_revision: string;
  fidelity: string;
  named_entities: string[];
  objectives: Array<Record<string, unknown>>;
  evidence_slots: Array<Record<string, unknown>>;
  acceptance_checks: Array<Record<string, unknown>>;
  deliverable_schemas: Array<Record<string, unknown>>;
  coverage_thresholds: Record<string, number>;
  validation_thresholds: Record<string, number>;
}
