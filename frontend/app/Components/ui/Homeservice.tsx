"use client";

import React from 'react';
import { useRouter } from 'next/navigation';
import Card from './Card';

const Homeservice: React.FC = () => {
    const router = useRouter();

    return (
        <div className="flex flex-col items-stretch justify-center gap-6 rounded-lg bg-slate-200 p-6 text-center md:flex-row md:items-center">
            <Card
                title="Buy a home"
                description="Find your place with an immersive photo experience and the most listings, including things you won’t find anywhere else."
                buttonText="Browse homes"
                onClick={() => router.push('/properties?listing_type=sale')}
                imageNumber={1}
            />
            <Card
                title="Sell a home"
                description="No matter what path you take to sell your home, we can help you navigate a successful sale."
                buttonText="See your options"
                onClick={() => router.push('/provider/listings')}
                imageNumber={2}
            />
             <Card
                title="Rent a home"
                description="We’re creating a seamless online experience—from shopping on the largest rental network, to applying, to paying rent."
                buttonText="Find rentals"
                onClick={() => router.push('/properties?listing_type=rent')}
                imageNumber={3}
            />
        </div>
    );
};

export default Homeservice;
