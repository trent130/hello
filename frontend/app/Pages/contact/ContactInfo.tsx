import { Clock, Mail, MapPin, Phone } from "lucide-react";

import { Card } from "../../Components/ui";

const iconClassName = "mt-1 h-6 w-6 shrink-0 text-brand";

export default function ContactInfo() {
  return (
    <Card className="bg-surface p-8">
      <h3 className="mb-6 font-display text-lg font-semibold text-foreground">
        Contact information
      </h3>
      <div className="space-y-6">
        <div className="flex items-start">
          <MapPin aria-hidden="true" className={iconClassName} />
          <div className="ml-4">
            <p className="text-sm font-medium text-foreground">Address</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Kimathi Street<br />
              Nairobi CBD<br />
              Nairobi, Kenya
            </p>
          </div>
        </div>

        <div className="flex items-start">
          <Phone aria-hidden="true" className={iconClassName} />
          <div className="ml-4">
            <p className="text-sm font-medium text-foreground">Phone</p>
            <p className="mt-1 text-sm text-muted-foreground">+254 700 000 000</p>
          </div>
        </div>

        <div className="flex items-start">
          <Mail aria-hidden="true" className={iconClassName} />
          <div className="ml-4">
            <p className="text-sm font-medium text-foreground">Email</p>
            <p className="mt-1 text-sm text-muted-foreground">support@nyumba.co.ke</p>
          </div>
        </div>

        <div className="flex items-start">
          <Clock aria-hidden="true" className={iconClassName} />
          <div className="ml-4">
            <p className="text-sm font-medium text-foreground">Business Hours</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Monday - Friday: 9:00 AM - 6:00 PM<br />
              Saturday: 10:00 AM - 4:00 PM<br />
              Sunday: Closed
            </p>
          </div>
        </div>
      </div>
    </Card>
  );
}
