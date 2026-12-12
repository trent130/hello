"use client";
import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient } from '@/app/libs/api';
import { Alert, Badge, Card, EmptyState, Spinner } from '@/app/Components/ui';

interface PaymentSummary {
  id: number;
  price: string;
  payment_mode: string;
  description: string;
  added_at: string;
}

// Mirrors payment.serializers.TransactionSerializer.
interface TransactionRecord {
  id: number;
  amount: string;
  date_paid: string;
  transaction_desc: string;
  status: string;
  transaction_type: string;
  payment: number;
  payment_details: PaymentSummary;
}

interface InvoicesTableProps {
  currentPage: number;
}

type BadgeVariant = 'neutral' | 'brand' | 'success' | 'warning' | 'destructive';

const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  paid: 'success',
  succeeded: 'success',
  settled: 'success',
  refunded: 'warning',
  unsettled: 'warning',
  pending: 'warning',
  processing: 'warning',
  failed: 'destructive',
  cancelled: 'destructive',
  canceled: 'destructive',
  chargeback: 'destructive',
};

function statusVariant(value: string): BadgeVariant {
  return STATUS_VARIANTS[value.trim().toLowerCase()] ?? 'neutral';
}

export default function InvoicesTable({ currentPage }: InvoicesTableProps) {
  const [transactions, setTransactions] = useState<TransactionRecord[]>([]);
  const [totalCount, setTotalCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const params: Record<string, string> = { page: String(currentPage) };

      const response = await apiClient.get<
        TransactionRecord[] | { results: TransactionRecord[]; count?: number }
      >('/payment/transactions/', {
        authenticated: true,
        query: params,
      });

      const records = Array.isArray(response) ? response : response?.results ?? [];
      const count = Array.isArray(response) ? null : response?.count ?? null;

      setTransactions(records);
      setTotalCount(count);
    } catch (err) {
      console.error('Failed to fetch invoices', err);
      setError(err instanceof Error ? err.message : 'Failed to fetch invoices');
      setTransactions([]);
      setTotalCount(null);
    } finally {
      setLoading(false);
    }
  }, [currentPage]);

  useEffect(() => {
    void fetchTransactions();
  }, [fetchTransactions]);

  const formattedTotal = useMemo(() => {
    if (totalCount === null) {
      return transactions.length;
    }
    return totalCount;
  }, [transactions.length, totalCount]);

  if (loading) {
    return (
      <div className="flex items-center justify-center rounded-card border border-border bg-surface p-8">
        <Spinner label="Loading invoices…" className="h-6 w-6 text-brand" />
      </div>
    );
  }

  if (error) {
    return (
      <Alert variant="destructive" title="Could not load invoices">
        {error}
      </Alert>
    );
  }

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between border-b border-border px-4 py-3 text-sm text-muted-foreground">
        <span>Showing {transactions.length} of {formattedTotal} invoices</span>
      </div>
      {transactions.length === 0 ? (
        <EmptyState
          className="rounded-none border-0"
          title="No invoices found"
          description="Invoices will appear here once a payment has been recorded."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-border">
            <caption className="sr-only">Invoices</caption>
            <thead className="bg-surface-muted">
              <tr>
                <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">Invoice</th>
                <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">Description</th>
                <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">Status</th>
                <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">Total</th>
                <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">Paid</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-surface">
              {transactions.map((transaction) => {
                const statusLabel = transaction.status || transaction.transaction_type;
                return (
                  <tr key={transaction.id}>
                    <td className="whitespace-nowrap px-6 py-4 text-sm font-medium text-foreground">
                      #{transaction.payment_details?.id ?? transaction.payment}
                    </td>
                    <td className="px-6 py-4 text-sm text-foreground">
                      {transaction.payment_details?.description || transaction.transaction_desc}
                    </td>
                    <td className="whitespace-nowrap px-6 py-4 text-sm">
                      <Badge variant={statusVariant(statusLabel)} className="capitalize">
                        {statusLabel}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap px-6 py-4 text-sm font-medium text-foreground">
                      {Intl.NumberFormat('en-KE', {
                        style: 'currency',
                        currency: 'KES',
                      }).format(Number(transaction.amount))}
                    </td>
                    <td className="whitespace-nowrap px-6 py-4 text-sm text-muted-foreground">
                      {new Date(transaction.date_paid).toLocaleString()}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
