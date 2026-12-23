/** The request got no answer at all: no connection, a stopped server, a refused origin. */
export class NetworkError extends TypeError {
  constructor(cause: TypeError) {
    super(cause.message, { cause });
    this.name = "NetworkError";
  }
}
