import React from 'react';
import { Card } from '../../Components/ui';
import { SectionHeading } from '../../Components/ui/SectionHeading';
import ContactForm from '../contact/ContactForm';
import ContactInfo from '../contact/ContactInfo';

function Contact() {
  return (
    <main className="min-h-screen bg-background px-4 pt-10 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-content pb-16">
        <SectionHeading
          as="h1"
          reference="Sheet C-05"
          description="Send us a message and we'll respond as soon as possible."
          className="mb-8"
        >
          Contact us
        </SectionHeading>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <Card className="p-6 md:p-8">
              <h2 className="mb-6 font-display text-xl font-semibold text-foreground">
                Send us a message
              </h2>
              <ContactForm />
            </Card>
          </div>

          <div className="lg:col-span-1">
            <ContactInfo />
          </div>
        </div>
      </div>
    </main>
  );
}

export default Contact;
