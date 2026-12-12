import InvoicesTable from '@/app/Pages/invoices/InvoicesTable';
import { Suspense } from 'react';

export default async function Page({
    searchParams,
}: {
    searchParams?: Promise<{
        page?: string;
    }>;
}) {
    const resolvedSearchParams = await searchParams;
    const currentPage = Number(resolvedSearchParams?.page) || 1;

    return (
        <div className="w-full px-4 pb-16 pt-10">
            <div className="flex w-full items-center justify-between">
                <h1 className="text-2xl font-bold text-foreground">Invoices</h1>
            </div>
            <Suspense key={currentPage}>
                <InvoicesTable currentPage={currentPage} />
            </Suspense>
        </div>
    );
}
