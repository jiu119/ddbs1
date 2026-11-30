import { requestData } from './http'
import type { BookDetailResult, BookListItem, ListResult } from '@/types/api'
export function getBooks(params: { q?: string; isbn?: string; category?: string; campus_id?: string; page?: number; page_size?: number }) { return requestData<ListResult<BookListItem>>({ method: 'GET', url: '/books', params }) }
export function getBook(bookId: string, campusId?: string) { return requestData<BookDetailResult>({ method: 'GET', url: `/books/${encodeURIComponent(bookId)}`, params: campusId ? { campus_id: campusId } : {} }) }
