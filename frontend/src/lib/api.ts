import axios, { AxiosError } from 'axios'
import type {
  Account,
  AccountFields,
  AdminDashboard,
  AnalystDashboard,
  AnalystFinding,
  AnalystFindingPage,
  IncidentComparison,
  NewFinding,
  Officer,
  OfficerDashboard,
  Patterns,
  Role,
  SecurityLimits,
  SuperintendentDashboard,
  ActivityItem,
  AlertDetail,
  AlertPage,
  AlertStatus,
  EarlierCalls,
  AppSettings,
  AuditPage,
  Category,
  ChannelLayout,
  DashboardOverview,
  ComputerLoad,
  Engine,
  Evaluation,
  Facility,
  IncidentDetail,
  IncidentPage,
  IncidentStatus,
  IntelligencePage,
  LanguageCode,
  Joining,
  LiveDetail,
  Notices,
  LiveList,
  LiveLoad,
  LiveSources,
  NewTelephone,
  OfficerWorkload,
  Priority,
  Profile,
  ProfileDetails,
  RecordingDetail,
  RecordingPage,
  RecordingRow,
  RecordingStatus,
  Report,
  ReportSection,
  SystemHealth,
  Telephone,
  TelephoneDetail,
  TelephoneFields,
  TelephoneList,
  TelephoneStatus,
  UploadRules,
  User,
  Verdict,
} from './types'

const liveSoundUrl = (code: string, start: number, seconds: number) =>
  `/api/live/${encodeURIComponent(code)}/sound?start=${start.toFixed(2)}&seconds=${seconds.toFixed(2)}`

/** The session lives in an HttpOnly cookie, so no token is ever readable from JavaScript. */
const http = axios.create({ baseURL: '/api', timeout: 20_000 })

let onSignedOut: () => void = () => {}
export function setSignedOutHandler(handler: () => void) {
  onSignedOut = handler
}

http.interceptors.response.use(undefined, (error: AxiosError) => {
  if (error.response?.status === 401 && !error.config?.url?.startsWith('/auth/')) onSignedOut()
  return Promise.reject(error)
})

export function errorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string') return detail
    // The dev proxy answers 500 or 502 with no JSON body when the backend is not running.
    if (!error.response || error.response.status >= 500)
      return 'The server is not answering. Check that the backend is running, then try again.'
  }
  return 'Something went wrong. Try again.'
}

/** Where: one station, or one block of one prison. */
export interface PlaceFilters {
  telephone?: string
  prison?: string
  block?: string
}

export interface AlertFilters extends PlaceFilters {
  /** Facility ID. */
  facility?: string
  start: string
  end: string
  category?: Category
  priority?: Priority
}

export interface AlertQuery extends AlertFilters {
  status?: AlertStatus
  q?: string
  sort?: 'newest' | 'oldest' | 'priority'
  assigned?: 'me' | 'nobody'
  in_incident?: boolean
  /** Only alerts from calls in progress. */
  active_call?: boolean
  page?: number
  page_size?: number
}

export interface IncidentQuery {
  status?: IncidentStatus
  q?: string
  mine?: boolean
  /** Only those waiting for closure approval. */
  awaiting?: boolean
  sort?: 'updated' | 'newest' | 'priority'
  page?: number
  page_size?: number
}

export interface AuditQuery {
  area?:
    | 'alert'
    | 'incident'
    | 'live'
    | 'recording'
    | 'auth'
    | 'profile'
    | 'telephone'
    | 'report'
    | 'settings'
    | 'user'
    | 'facility'
    | 'finding'
    | 'access'
  q?: string
  page?: number
  page_size?: number
}

export interface RecordingQuery {
  q?: string
  status?: RecordingStatus
  language?: LanguageCode
  flagged?: boolean
  telephone?: string
  facility?: string
  category?: Category
  start?: string
  end?: string
  page?: number
  page_size?: number
}

export interface UploadRequest {
  file: File
  title: string
  telephone_code: string
  location: string
  language: LanguageCode | 'auto'
  /** Empty: nobody has said how the audio keeps the two sides, so nothing is assumed. */
  channel_layout: ChannelLayout | ''
  authorization_reference: string
  is_demo: boolean
}

const get = async <T>(url: string, params?: object) => (await http.get<T>(url, { params })).data

const telephoneStep = async (code: string, step: string, body?: object) =>
  (await http.post<Telephone>(`/telephones/${encodeURIComponent(code)}/${step}`, body)).data

const queryString = (values: object) =>
  new URLSearchParams(
    Object.entries(values).filter((entry): entry is [string, string] => Boolean(entry[1])),
  )

const alertStep = async (code: string, step: string, body?: object) =>
  (await http.post<AlertDetail>(`/alerts/${encodeURIComponent(code)}/${step}`, body)).data
const incidentStep = async (code: string, step: string, body?: object) =>
  (await http.post<IncidentDetail>(`/incidents/${encodeURIComponent(code)}/${step}`, body)).data

export const api = {
  me: async (): Promise<User | null> => {
    try {
      return await get<User>('/auth/me')
    } catch (error) {
      if (error instanceof AxiosError && error.response?.status === 401) return null
      throw error
    }
  },
  login: async (username: string, password: string) =>
    (await http.post<User>('/auth/login', { username, password })).data,
  logout: () => http.post('/auth/logout'),

  profile: () => get<Profile>('/profile'),
  saveProfile: async (details: ProfileDetails) =>
    (await http.patch<Profile>('/profile', details)).data,
  changePassword: (current_password: string, new_password: string, confirm_password: string) =>
    http.post('/profile/password', { current_password, new_password, confirm_password }),
  /** The time makes the browser load a new photo instead of showing the old one. */
  photoUrl: (changedAt: string) => `/api/profile/photo?v=${encodeURIComponent(changedAt)}`,
  savePhoto: async (photo: Blob) =>
    (await http.post<Profile>('/profile/photo', photo, { headers: { 'Content-Type': 'image/jpeg' } }))
      .data,
  removePhoto: async () => (await http.delete<Profile>('/profile/photo')).data,

  adminDashboard: () => get<AdminDashboard>('/dashboard/admin'),
  superintendentDashboard: () => get<SuperintendentDashboard>('/dashboard/superintendent'),
  officerDashboard: () => get<OfficerDashboard>('/dashboard/officer'),
  analystDashboard: () => get<AnalystDashboard>('/dashboard/analyst'),

  accounts: () => get<Account[]>('/users'),
  roles: () => get<Role[]>('/users/roles'),
  createAccount: async (
    body: AccountFields & { username: string; password: string; confirm_password: string },
  ) => (await http.post<Account>('/users', body)).data,
  changeAccount: async (id: number, body: AccountFields) =>
    (await http.patch<Account>(`/users/${id}`, body)).data,
  setAccountActive: async (id: number, active: boolean) =>
    (await http.post<Account>(`/users/${id}/${active ? 'activate' : 'deactivate'}`)).data,
  setAccountPassword: async (id: number, password: string, confirm_password: string) =>
    (await http.post<Account>(`/users/${id}/password`, { password, confirm_password })).data,

  patterns: (filters: AlertFilters) => get<Patterns>('/analysis/patterns', filters),
  compareIncidents: (codes: string[]) =>
    get<IncidentComparison>(
      `/analysis/incidents?${new URLSearchParams(codes.map((code) => ['code', code]))}`,
    ),
  findings: (query: { open_only?: boolean; page: number; page_size: number }) =>
    get<AnalystFindingPage>('/findings', query),
  finding: (code: string) => get<AnalystFinding>(`/findings/${encodeURIComponent(code)}`),
  findingRecipients: () => get<Officer[]>('/findings/recipients'),
  submitFinding: async (body: NewFinding) => (await http.post<AnalystFinding>('/findings', body)).data,
  answerFinding: async (code: string, body: string) =>
    (await http.post<AnalystFinding>(`/findings/${encodeURIComponent(code)}/answer`, { body })).data,

  overview: (filters: AlertFilters) => get<DashboardOverview>('/dashboard/overview', filters),
  activity: (limit: number) => get<ActivityItem[]>('/dashboard/activity', { limit }),
  /** Tells the server when nobody has the page in front, so that asking does not count as activity. */
  notices: async () =>
    (
      await http.get<Notices>('/alerts/notifications', {
        headers: document.hidden ? { 'X-Unattended': '1' } : {},
      })
    ).data,
  /** For this user only. The alerts themselves stay as they are. */
  markRead: async (what: { codes: string[] } | { raised_until: string }) =>
    (await http.post<Notices>('/alerts/read', what)).data,
  alerts: (query: AlertQuery) => get<AlertPage>('/alerts', query),
  alert: (code: string) => get<AlertDetail>(`/alerts/${encodeURIComponent(code)}`),
  earlierCalls: (code: string) =>
    get<EarlierCalls>(`/alerts/${encodeURIComponent(code)}/earlier-calls`),
  health: () => get<SystemHealth>('/system/health'),
  computerLoad: () => get<ComputerLoad>('/system/load'),

  acknowledgeAlert: (code: string) => alertStep(code, 'acknowledge'),
  assignAlert: (code: string, officer_id: number) => alertStep(code, 'assign', { officer_id }),
  remarkOnAlert: (code: string, body: string) => alertStep(code, 'remarks', { body }),
  recordFinding: (code: string, verdict: Verdict, note: string) =>
    alertStep(code, 'finding', { verdict, note }),
  escalateAlert: (code: string, reason: string) => alertStep(code, 'escalate', { reason }),
  resolveAlert: (code: string, note: string) => alertStep(code, 'resolve', { note }),
  reopenAlert: (code: string, reason: string) => alertStep(code, 'reopen', { reason }),

  officers: () => get<OfficerWorkload[]>('/officers'),
  audit: (query: AuditQuery) => get<AuditPage>('/audit', query),

  incidents: (query: IncidentQuery) => get<IncidentPage>('/incidents', query),
  incident: (code: string) => get<IncidentDetail>(`/incidents/${encodeURIComponent(code)}`),
  createIncident: async (body: { title: string; description: string; alert_codes: string[] }) =>
    (await http.post<IncidentDetail>('/incidents', body)).data,
  linkAlerts: (code: string, alert_codes: string[]) => incidentStep(code, 'alerts', { alert_codes }),
  unlinkAlert: (code: string, alert: string, reason: string) =>
    incidentStep(code, `alerts/${encodeURIComponent(alert)}/unlink`, { reason }),
  setIncidentOfficers: (code: string, officer_ids: number[]) =>
    incidentStep(code, 'officers', { officer_ids }),
  remarkOnIncident: (code: string, body: string) => incidentStep(code, 'remarks', { body }),
  startIncident: (code: string) => incidentStep(code, 'start'),
  requestClosure: (code: string, note: string) => incidentStep(code, 'closure', { note }),
  returnIncident: (code: string, reason: string) => incidentStep(code, 'return', { reason }),
  resolveIncident: (code: string, note: string) => incidentStep(code, 'resolve', { note }),
  reopenIncident: (code: string, reason: string) => incidentStep(code, 'reopen', { reason }),

  uploadRules: () => get<UploadRules>('/recordings/upload-rules'),
  recordings: (query: RecordingQuery) => get<RecordingPage>('/recordings', query),
  recording: (code: string) => get<RecordingDetail>(`/recordings/${encodeURIComponent(code)}`),
  recordingAudioUrl: (code: string) => `/api/recordings/${encodeURIComponent(code)}/audio`,
  upload: async (request: UploadRequest, onProgress: (share: number) => void) => {
    const { data } = await http.postForm<RecordingRow>('/recordings', request, {
      timeout: 0, // a large file on a slow connection can take minutes
      onUploadProgress: ({ progress }) => onProgress(progress ?? 0),
    })
    return data
  },
  processRecording: async (code: string) =>
    (await http.post<RecordingRow>(`/recordings/${encodeURIComponent(code)}/process`)).data,
  intelligence: (query: { outcome?: 'flagged' | 'clear'; page: number; page_size: number }) =>
    get<IntelligencePage>('/intelligence', query),
  engine: () => get<Engine>('/intelligence/engine'),
  checkEngine: async () => (await http.post<Engine>('/intelligence/engine/check')).data,

  evaluation: () => get<Evaluation | null>('/intelligence/evaluation'),

  telephones: (query: PlaceFilters & { q?: string; status?: TelephoneStatus } = {}) =>
    get<TelephoneList>('/telephones', query),
  telephone: (code: string) => get<TelephoneDetail>(`/telephones/${encodeURIComponent(code)}`),
  addTelephones: async (telephones: NewTelephone[]) =>
    (await http.post<Telephone[]>('/telephones/bulk', { telephones })).data,
  changeTelephone: async (code: string, changes: Partial<Omit<TelephoneFields, 'code'>>) =>
    (await http.patch<Telephone>(`/telephones/${encodeURIComponent(code)}`, changes)).data,
  nextTelephoneCode: () => get<{ code: string }>('/telephones/next-code'),
  facilities: () => get<Facility[]>('/facilities'),
  addFacility: async (body: { name: string; place: string; is_demo: boolean }) =>
    (await http.post<Facility>('/facilities', body)).data,
  changeFacility: async (code: string, body: { name?: string; place?: string }) =>
    (await http.patch<Facility>(`/facilities/${encodeURIComponent(code)}`, body)).data,
  renewAccessNumber: (code: string) => telephoneStep(code, 'access-number'),
  setTelephoneActive: (code: string, active: boolean) =>
    telephoneStep(code, active ? 'activate' : 'deactivate'),
  setTelephoneFeed: (code: string, connected: boolean) =>
    telephoneStep(code, 'feed', { connected }),

  report: (filters: AlertFilters) => get<Report>('/reports', filters),
  reportUrl: (section: ReportSection, filters: AlertFilters) =>
    `/api/reports/${section}.csv?${queryString(filters)}`,

  settings: () => get<AppSettings>('/settings'),
  retentionPreview: (days: number) => get<{ due: number }>('/settings/retention/preview', { days }),
  setRetention: async (enabled: boolean, days: number) =>
    (await http.post<AppSettings>('/settings/retention', { enabled, days })).data,
  setSecurity: async (limits: SecurityLimits) =>
    (await http.post<AppSettings>('/settings/security', limits)).data,
  setCategories: async (lowest: Record<Category, Priority>) =>
    (await http.post<AppSettings>('/settings/categories', { lowest })).data,
  runRetention: async () =>
    (await http.post<{ deleted: number }>('/settings/retention/run')).data,

  liveSources: () => get<LiveSources>('/live/sources'),
  liveLoad: () => get<LiveLoad>('/live/load'),
  liveSessions: () => get<LiveList>('/live'),
  liveSession: (code: string) => get<LiveDetail>(`/live/${encodeURIComponent(code)}`),
  startLive: async (
    source: { telephone_code: string } & (
      | { scenario: string }
      | { recording_code: string; visitor_recording_code?: string }
    ),
  ) =>
    (await http.post<LiveDetail>('/live', source)).data,
  /** A real call between two phones, which join as `joining` says. */
  startCall: async (telephone_code: string) =>
    (await http.post<LiveDetail>('/live/calls', { telephone_code })).data,
  joining: (code: string) => get<Joining>(`/live/${encodeURIComponent(code)}/joining`),
  reopenPlace: async (code: string, side: 'prison' | 'visitor') =>
    (await http.post<Joining>(`/live/${encodeURIComponent(code)}/joining/${side}`)).data,
  liveSound: async (code: string, start: number, seconds: number) =>
    (
      await http.get<ArrayBuffer>(liveSoundUrl(code, start, seconds), {
        baseURL: '',
        responseType: 'arraybuffer',
      })
    ).data,
  liveSoundUrl,
  liveStep: async (code: string, step: 'pause' | 'resume' | 'stop') =>
    (await http.post<LiveDetail>(`/live/${encodeURIComponent(code)}/${step}`)).data,
  liveStreamUrl: (code: string) =>
    `${location.origin.replace(/^http/, 'ws')}/api/live/${encodeURIComponent(code)}/stream`,

  alertExportUrl: ({ page: _page, page_size: _size, sort: _sort, ...filters }: AlertQuery) =>
    `/api/alerts/export.csv?${queryString(filters)}`,
}
