import { useQuery } from "@tanstack/react-query";
import { Database, FileArchive, FileSpreadsheet, HardDrive, Users } from "lucide-react";

import { ErrorState, LoadingGrid, PageHeader } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/services/api";
import { formatDate } from "@/utils/format";

function size(bytes: number | null) {
  if (bytes === null) return "—";
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${(bytes / 1024).toFixed(0)} KB`;
}

export default function AdminPage() {
  const { user } = useAuth();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin", "overview"], queryFn: api.admin.overview, enabled: !!user?.is_admin,
  });

  if (!user?.is_admin) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Admin" />
        <Card><CardContent className="py-10 text-center text-sm text-muted-foreground">
          This page is only available to the local administrator account.
        </CardContent></Card>
      </div>
    );
  }
  if (isLoading) return <LoadingGrid />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const totalRows = data.tables.reduce((s, t) => s + t.rows, 0);
  return (
    <div className="animate-fade-in space-y-6">
      <PageHeader
        title="Admin · Database"
        description="Where FinPilot stores its data, what's in it, and full exports. All financial data is simulated."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button asChild><a href={api.exportUrls.admin("xlsx")} download><FileSpreadsheet /> Download Excel (.xlsx)</a></Button>
            <Button asChild variant="outline"><a href={api.exportUrls.admin("csv")} download><FileArchive /> Download CSV (.zip)</a></Button>
          </div>
        }
      />

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><HardDrive className="h-4 w-4" /> Database file</CardTitle>
          <CardDescription>A single local {data.database.engine} file. Nothing is stored in the cloud.</CardDescription></CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="grid gap-3 sm:grid-cols-3">
            <div><p className="text-xs text-muted-foreground">Engine</p><p className="font-medium">{data.database.engine}</p></div>
            <div><p className="text-xs text-muted-foreground">File size</p><p className="font-medium tabular">{size(data.database.size_bytes)}</p></div>
            <div><p className="text-xs text-muted-foreground">Total rows</p><p className="font-medium tabular">{totalRows.toLocaleString()}</p></div>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Location on this computer</p>
            <code className="mt-1 block break-all rounded-md bg-secondary px-3 py-2 text-xs">{data.database.path ?? "—"}</code>
          </div>
          <p className="text-xs text-muted-foreground">
            To browse it table by table, open this file in the free <span className="font-medium text-foreground">DB Browser for SQLite</span> (sqlitebrowser.org).
            Exports never include password hashes; money columns are in dollars.
          </p>
        </CardContent>
      </Card>

      <div className="grid gap-6 xl:grid-cols-[1fr_2fr]">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><Database className="h-4 w-4" /> Tables</CardTitle></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-xs text-muted-foreground"><th className="py-2 font-medium">Table</th><th className="py-2 text-right font-medium">Rows</th></tr></thead>
              <tbody>
                {data.tables.map((t) => (
                  <tr key={t.table} className="border-b last:border-0"><td className="py-1.5 font-mono text-xs">{t.table}</td><td className="py-1.5 text-right tabular">{t.rows.toLocaleString()}</td></tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><Users className="h-4 w-4" /> Users ({data.users.length})</CardTitle></CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 font-medium">Name</th><th className="py-2 font-medium">Email</th>
                  <th className="py-2 text-right font-medium">Accounts</th><th className="py-2 text-right font-medium">Transactions</th>
                  <th className="py-2 pl-4 font-medium">Joined</th>
                </tr>
              </thead>
              <tbody>
                {data.users.map((u) => (
                  <tr key={u.id} className="border-b last:border-0">
                    <td className="py-2">{u.full_name} {u.is_demo && <Badge variant="warning" className="ml-1">Demo</Badge>}{u.is_admin && <Badge variant="secondary" className="ml-1">Admin</Badge>}</td>
                    <td className="py-2 text-muted-foreground">{u.email}</td>
                    <td className="py-2 text-right tabular">{u.accounts}</td>
                    <td className="py-2 text-right tabular">{u.transactions}</td>
                    <td className="py-2 pl-4 text-muted-foreground">{formatDate(u.created_at.slice(0, 10), "short")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
