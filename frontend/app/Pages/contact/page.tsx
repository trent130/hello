import React from 'react';
import { Card } from '../../Components/ui';
import ContactForm from '../contact/ContactForm';
import ContactInfo from '../contact/ContactInfo';

function Contact() {
  return (
    <div className="min-h-screen bg-surface-muted pt-16">
      {/* Header */}
      <header className="bg-surface shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <h1 className="text-2xl font-bold text-foreground">Contact Us</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            We&apos;d love to hear from you. Send us a message and we&apos;ll respond as soon as possible.
          </p>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Contact Form */}
          <div className="lg:col-span-2">
            <Card className="p-6 md:p-8">
              <h2 className="text-xl font-semibold text-foreground mb-6">Send us a Message</h2>
              <ContactForm />
            </Card>
          </div>

          {/* Contact Information */}
          <div className="lg:col-span-1">
            <ContactInfo />
          </div>
        </div>
      </main>
    </div>
  );
}

export default Contact;
