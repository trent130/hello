"use client";

import { useForm } from "react-hook-form";
import { Send } from "lucide-react";

import { Button, Field, Input, Textarea } from "../../Components/ui";

type FormData = {
  name: string;
  email: string;
  subject: string;
  message: string;
};

export default function ContactForm() {
  const {
    register,
    handleSubmit,
    formState: { errors },
    reset,
  } = useForm<FormData>();

  const onSubmit = (data: FormData) => {
    const subject = encodeURIComponent(data.subject);
    const body = encodeURIComponent(`${data.message}\n\nFrom: ${data.name} <${data.email}>`);
    window.location.href = `mailto:support@nyumba.co.ke?subject=${subject}&body=${body}`;
    reset();
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
      <div className="grid gap-5 sm:grid-cols-2">
        <Field id="name" label="Name" error={errors.name?.message}>
          {(props) => (
            <Input
              type="text"
              autoComplete="name"
              {...props}
              {...register("name", { required: "Name is required" })}
            />
          )}
        </Field>

        <Field id="email" label="Email" error={errors.email?.message}>
          {(props) => (
            <Input
              type="email"
              autoComplete="email"
              {...props}
              {...register("email", {
                required: "Email is required",
                pattern: {
                  value: /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i,
                  message: "Invalid email address",
                },
              })}
            />
          )}
        </Field>
      </div>

      <Field id="subject" label="Subject" error={errors.subject?.message}>
        {(props) => (
          <Input
            type="text"
            {...props}
            {...register("subject", { required: "Subject is required" })}
          />
        )}
      </Field>

      <Field id="message" label="Message" error={errors.message?.message}>
        {(props) => (
          <Textarea
            rows={5}
            {...props}
            {...register("message", {
              required: "Message is required",
              minLength: {
                value: 10,
                message: "Message must be at least 10 characters",
              },
            })}
          />
        )}
      </Field>

      <Button type="submit" size="lg" className="w-full">
        <Send aria-hidden="true" className="h-4 w-4" />
        Send Message
      </Button>
      <p className="text-center text-xs text-muted-foreground">
        This opens your email client with the message ready to send.
      </p>
    </form>
  );
}
