model CompilerSmoke
  parameter Real tau = 600;
  input Real u;
  output Real y(start=0, fixed=true);
equation
  der(y) = (u - y) / tau;
end CompilerSmoke;
