export interface Db {
  query<Row>(sql: string, params?: unknown[]): Promise<Row[]>;
}
