export type CampusId = 'NORTH' | 'EAST' | 'SOUTH'
export type UserRole = 'READER' | 'LIBRARIAN' | 'SYS_ADMIN'
export type InventoryStatus = 'AVAILABLE' | 'BORROWED' | 'RESERVED' | 'IN_TRANSIT' | 'MAINTENANCE' | 'LOST'
export type LoanStatus = 'OPEN' | 'OVERDUE' | 'RETURNED'
export interface ApiEnvelope<T> { data: T; meta: { request_id: string; as_of?: string } }
export interface ApiErrorBody { error?: { code?: string; message?: string; details?: unknown }; meta?: { request_id?: string } }
export interface PageInfo { page: number; page_size: number; total: number; has_more: boolean }
export interface UserContext { user_id: string; username: string; role: UserRole; home_campus_id: CampusId; campus_scope: CampusId[]; reader_id: string | null }
export interface LoginResult { access_token: string; token_type: string; expires_at: string; user: UserContext }
export interface Reader { reader_id: string; home_campus_id: CampusId; card_no: string; name: string; email: string | null; phone: string | null; status: string; max_loans: number; version: number }
export interface Book { book_id: string; isbn: string; title: string; author: string | null; publisher: string | null; published_on: string | null; category: string | null; keywords: string | null; version: number }
export interface BookListItem { book: Book; total_copies: number; available_copies: number }
export interface BookHolding { campus_id: CampusId; total: number; available: number; in_transit: number; shelf_locations: string[] }
export interface Inventory { copy_id: string; book_id: string; campus_id: CampusId; barcode: string; status: InventoryStatus; shelf_location: string; version: number; created_at?: string; updated_at?: string }
export interface InventorySearchItem { book_id: string; title: string; author: string | null; campuses: BookHolding[] }
export interface Loan { loan_id: string; campus_id: CampusId; copy_id: string; reader_id: string; reader_home_campus_id: CampusId; reader_name_snapshot: string; reader_version: number; borrowed_at: string; due_at: string; returned_at: string | null; status: LoanStatus; return_operator_id: string | null }
export interface ListResult<T> { items: T[]; page_info: PageInfo }
export interface BookDetailResult { book: Book; holdings: BookHolding[] }
export const campuses: { id: CampusId; name: string }[] = [{ id: 'NORTH', name: '北校区' }, { id: 'EAST', name: '东校区' }, { id: 'SOUTH', name: '南校区' }]
export const campusName = (id: string) => campuses.find(x => x.id === id)?.name ?? id
