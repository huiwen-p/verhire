export const badRawQueryRepo = {
  run: (db: { query: (sql: string) => Promise<unknown> }): Promise<unknown> => db.query('SELECT 1'),
};
